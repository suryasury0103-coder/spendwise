from datetime import datetime, timezone
from flask import Blueprint, request, jsonify, session, current_app
from ..db import get_db
from ..security import (
    hash_password, verify_password, validate_password_strength,
    create_session_token, rate_limit_auth, login_required,
    get_current_user_id, get_csrf_token
)
from ..migrations import claim_legacy_data_for_user, has_unclaimed_legacy_data

auth_bp = Blueprint('auth', __name__)

DEFAULT_APPS = ['Google Pay', 'PhonePe', 'Paytm', 'BHIM UPI', 'Amazon Pay']


@auth_bp.route('/api/auth/register', methods=['POST'])
@rate_limit_auth
def register():
    data = request.get_json(silent=True) or request.form
    username = (data.get('username') or '').strip()
    email = (data.get('email') or '').strip().lower()
    password = data.get('password') or ''
    full_name = (data.get('full_name') or username).strip()
    device_name = (data.get('device_name') or 'Web Browser').strip()

    if not username or len(username) < 3:
        return jsonify({'error': 'Username must be at least 3 characters.'}), 400
    if not email or '@' not in email:
        return jsonify({'error': 'A valid email address is required.'}), 400

    ok, msg = validate_password_strength(password)
    if not ok:
        return jsonify({'error': msg}), 400

    db = get_db()
    if db.is_postgres:
        existing = (
            db.execute('SELECT id FROM spendwise_auth_lookup(?)', (username,)).fetchone()
            or db.execute('SELECT id FROM spendwise_auth_lookup(?)', (email,)).fetchone()
        )
    else:
        existing = db.execute(
            'SELECT id FROM users WHERE LOWER(username) = LOWER(?) OR LOWER(email) = LOWER(?)',
            (username, email)
        ).fetchone()
    if existing:
        return jsonify({'error': 'Username or email is already registered.'}), 409

    now = datetime.now(timezone.utc).isoformat()
    pw_hash = hash_password(password)
    user_id = db.insert_returning_id(
        'INSERT INTO users (username, email, password_hash, full_name, created_at) VALUES (?, ?, ?, ?, ?)',
        (username, email, pw_hash, full_name, now)
    )
    # Bind verified user context before inserting into RLS-protected tables
    db.set_rls_user(user_id)

    db.execute(
        'INSERT INTO user_settings (user_id, updated_at) VALUES (?, ?)',
        (user_id, now)
    )
    for app_name in DEFAULT_APPS:
        db.execute(
            'INSERT INTO payment_integrations (user_id, app_name, updated_at) VALUES (?, ?, ?)',
            (user_id, app_name, now)
        )

    # Claim any legacy smart_expense_tracker records on first user registration (SQLite only)
    claimed = {'transactions': 0, 'budgets': 0}
    if not db.is_postgres:
        user_count = db.execute('SELECT COUNT(*) AS cnt FROM users').fetchone()['cnt']
        if user_count == 1 and has_unclaimed_legacy_data(db):
            claimed = claim_legacy_data_for_user(db, user_id)

    db.commit()

    token, token_id = create_session_token(
        user_id, device_name=device_name,
        lifetime_hours=current_app.config['JWT_LIFETIME_HOURS']
    )
    session['user_id'] = user_id
    session['token_id'] = token_id
    csrf_token = get_csrf_token()

    return jsonify({
        'message': 'Registration successful.',
        'token': token,
        'csrf_token': csrf_token,
        'claimed_legacy': claimed,
        'user': {'id': user_id, 'username': username, 'email': email, 'full_name': full_name}
    }), 201


@auth_bp.route('/api/auth/login', methods=['POST'])
@rate_limit_auth
def login():
    data = request.get_json(silent=True) or request.form
    identifier = (data.get('username') or data.get('email') or '').strip()
    password = data.get('password') or ''
    device_name = (data.get('device_name') or 'Web Browser').strip()

    if not identifier or not password:
        return jsonify({'error': 'Username/email and password are required.'}), 400

    db = get_db()
    if db.is_postgres:
        user = db.execute('SELECT * FROM spendwise_auth_lookup(?)', (identifier,)).fetchone()
    else:
        user = db.execute(
            'SELECT * FROM users WHERE LOWER(username) = LOWER(?) OR LOWER(email) = LOWER(?)',
            (identifier, identifier)
        ).fetchone()

    if not user or not user['is_active'] or not verify_password(user['password_hash'], password):
        return jsonify({'error': 'Invalid credentials.'}), 401

    db.set_rls_user(user['id'])

    token, token_id = create_session_token(
        user['id'], device_name=device_name,
        lifetime_hours=current_app.config['JWT_LIFETIME_HOURS']
    )
    session['user_id'] = user['id']
    session['token_id'] = token_id
    csrf_token = get_csrf_token()

    return jsonify({
        'message': 'Login successful.',
        'token': token,
        'csrf_token': csrf_token,
        'user': {
            'id': user['id'],
            'username': user['username'],
            'email': user['email'],
            'full_name': user['full_name']
        }
    }), 200


@auth_bp.route('/api/auth/logout', methods=['POST'])
@login_required
def logout():
    db = get_db()
    from flask import g
    token_id = getattr(g, 'authenticated_token_id', None) or session.get('token_id')
    if token_id:
        db.execute('UPDATE sessions SET revoked = 1 WHERE token_id = ?', (token_id,))
        db.commit()
    session.clear()
    return jsonify({'message': 'Logged out successfully.'}), 200


@auth_bp.route('/api/auth/me', methods=['GET'])
@login_required
def me():
    uid = get_current_user_id()
    db = get_db()
    user = db.execute(
        'SELECT id, username, email, full_name, created_at FROM users WHERE id = ?',
        (uid,)
    ).fetchone()
    return jsonify({'user': dict(user), 'csrf_token': get_csrf_token()}), 200


@auth_bp.route('/api/auth/change-password', methods=['POST'])
@login_required
def change_password():
    uid = get_current_user_id()
    data = request.get_json(silent=True) or {}
    current_pw = data.get('current_password') or ''
    new_pw = data.get('new_password') or ''

    db = get_db()
    user = db.execute('SELECT password_hash FROM users WHERE id = ?', (uid,)).fetchone()
    if not user or not verify_password(user['password_hash'], current_pw):
        return jsonify({'error': 'Current password is incorrect.'}), 400

    ok, msg = validate_password_strength(new_pw)
    if not ok:
        return jsonify({'error': msg}), 400

    db.execute('UPDATE users SET password_hash = ? WHERE id = ?', (hash_password(new_pw), uid))
    db.commit()
    return jsonify({'message': 'Password updated successfully.'}), 200


@auth_bp.route('/api/auth/sessions', methods=['GET'])
@login_required
def list_sessions():
    uid = get_current_user_id()
    db = get_db()
    from flask import g
    current_tid = getattr(g, 'authenticated_token_id', None)
    rows = db.execute(
        '''SELECT id, token_id, device_name, ip_address, created_at, expires_at, revoked
           FROM sessions WHERE user_id = ? AND revoked = 0 ORDER BY created_at DESC''',
        (uid,)
    ).fetchall()
    result = []
    for r in rows:
        item = dict(r)
        item['is_current'] = (r['token_id'] == current_tid)
        item.pop('token_id', None)
        result.append(item)
    return jsonify({'sessions': result}), 200


@auth_bp.route('/api/auth/sessions/<int:session_id>/revoke', methods=['POST'])
@login_required
def revoke_session(session_id):
    uid = get_current_user_id()
    db = get_db()
    cur = db.execute(
        'UPDATE sessions SET revoked = 1 WHERE id = ? AND user_id = ?',
        (session_id, uid)
    )
    db.commit()
    if cur.rowcount == 0:
        return jsonify({'error': 'Session not found.'}), 404
    return jsonify({'message': 'Session revoked.'}), 200
