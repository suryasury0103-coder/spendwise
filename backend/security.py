import time
import uuid
import secrets
import logging
from functools import wraps
from datetime import datetime, timedelta, timezone
from collections import defaultdict
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, InvalidHashError
from flask import request, jsonify, session, current_app, g
from .db import get_db

# OWASP-recommended Argon2id parameters tuned for 512 MB cloud containers (19 MiB)
_ph = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)

# In-memory sliding window rate limiter: {key: [timestamp, ...]}
_rate_buckets = defaultdict(list)

logger = logging.getLogger('spendwise.security')


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _ph.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def validate_password_strength(password: str):
    if not password or len(password) < 8:
        return False, 'Password must be at least 8 characters long.'
    if not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
        return False, 'Password must include both letters and numbers.'
    return True, ''


def check_rate_limit(key: str, max_requests: int, window_seconds: int = 60) -> bool:
    now = time.time()
    cutoff = now - window_seconds
    bucket = [t for t in _rate_buckets[key] if t > cutoff]
    if len(bucket) >= max_requests:
        _rate_buckets[key] = bucket
        return False
    bucket.append(now)
    _rate_buckets[key] = bucket
    return True


def rate_limit_auth(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        limit = current_app.config.get('RATE_LIMIT_AUTH_PER_MINUTE', 15)
        client_ip = request.remote_addr or 'unknown'
        if not check_rate_limit(f'auth:{client_ip}', limit, 60):
            return jsonify({'error': 'Too many authentication attempts. Please try again shortly.'}), 429
        return f(*args, **kwargs)
    return decorated


def create_session_token(user_id: int, device_name: str = 'Web Browser', lifetime_hours: int = 72):
    """Create a persistent session row and return a signed JWT."""
    db = get_db()
    token_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    expires = now + timedelta(hours=lifetime_hours)

    ip_addr = request.remote_addr or ''
    ua = (request.headers.get('User-Agent') or '')[:200]

    db.execute(
        '''INSERT INTO sessions (user_id, token_id, device_name, ip_address, user_agent, created_at, expires_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)''',
        (user_id, token_id, device_name[:100], ip_addr, ua, now.isoformat(), expires.isoformat())
    )
    db.commit()

    payload = {
        'sub': str(user_id),
        'jti': token_id,
        'iat': int(now.timestamp()),
        'exp': int(expires.timestamp()),
    }
    token = jwt.encode(payload, current_app.config['JWT_SECRET_KEY'], algorithm='HS256')
    return token, token_id


def decode_and_verify_token(token: str):
    """Verify JWT signature, expiry, and active session status in DB."""
    try:
        payload = jwt.decode(token, current_app.config['JWT_SECRET_KEY'], algorithms=['HS256'])
    except jwt.PyJWTError:
        return None

    token_id = payload.get('jti')
    user_id = payload.get('sub')
    if not token_id or not user_id:
        return None

    db = get_db()
    if db.is_postgres:
        sess = db.execute(
            'SELECT * FROM spendwise_session_lookup(?, ?)',
            (token_id, int(user_id))
        ).fetchone()
    else:
        sess = db.execute(
            '''SELECT s.id, s.user_id, s.revoked, s.expires_at, u.is_active
               FROM sessions s
               JOIN users u ON u.id = s.user_id
               WHERE s.token_id = ? AND s.user_id = ?''',
            (token_id, int(user_id))
        ).fetchone()

    if not sess or sess['revoked'] or not sess['is_active']:
        return None

    if datetime.fromisoformat(sess['expires_at']) < datetime.now(timezone.utc):
        return None

    return {'user_id': int(user_id), 'token_id': token_id}


def get_csrf_token():
    if 'csrf_token' not in session:
        session['csrf_token'] = secrets.token_urlsafe(32)
    return session['csrf_token']


def verify_csrf_for_session():
    """Verify CSRF token for cookie-authenticated state-changing requests."""
    if request.method in ('GET', 'HEAD', 'OPTIONS'):
        return True
    # Bearer-token requests (e.g., Android app / API clients) are exempt from cookie CSRF
    auth_header = request.headers.get('Authorization', '')
    if auth_header.startswith('Bearer '):
        return True
    if not session.get('user_id'):
        return True
    sent = request.headers.get('X-CSRF-Token') or (request.form.get('csrf_token') if request.form else None)
    expected = session.get('csrf_token')
    return bool(sent and expected and secrets.compare_digest(sent, expected))


def get_current_user_id():
    """Resolve authenticated user ID from Bearer JWT or Flask session (never from request body)."""
    if hasattr(g, 'authenticated_user_id'):
        return g.authenticated_user_id

    auth_header = request.headers.get('Authorization', '')
    if auth_header.startswith('Bearer '):
        token = auth_header[7:].strip()
        info = decode_and_verify_token(token)
        if info:
            g.authenticated_user_id = info['user_id']
            g.authenticated_token_id = info['token_id']
            get_db().set_rls_user(info['user_id'])
            return info['user_id']
        return None

    uid = session.get('user_id')
    tok_id = session.get('token_id')
    if uid and tok_id:
        db = get_db()
        if db.is_postgres:
            sess = db.execute(
                'SELECT revoked, expires_at FROM spendwise_session_lookup(?, ?)',
                (tok_id, uid)
            ).fetchone()
        else:
            sess = db.execute(
                'SELECT revoked, expires_at FROM sessions WHERE token_id = ? AND user_id = ?',
                (tok_id, uid)
            ).fetchone()
        if sess and not sess['revoked'] and datetime.fromisoformat(sess['expires_at']) > datetime.now(timezone.utc):
            g.authenticated_user_id = uid
            g.authenticated_token_id = tok_id
            db.set_rls_user(uid)
            return uid
        session.clear()
    return None


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        uid = get_current_user_id()
        if not uid:
            return jsonify({'error': 'Authentication required.'}), 401
        if not verify_csrf_for_session():
            return jsonify({'error': 'Invalid or missing CSRF token.'}), 403
        return f(*args, **kwargs)
    return decorated
