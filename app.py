import os
import time
import logging
import uuid
from datetime import date, datetime, timezone
from flask import Flask, render_template, request, redirect, jsonify, g
from flask_cors import CORS
from backend.config import Config
from backend.db import close_db, get_db, is_postgres_configured
from backend.migrations import init_and_migrate_db
from backend.security import get_current_user_id, get_csrf_token, login_required
from backend.categorizer import suggest_category
from backend.routes.auth_routes import auth_bp
from backend.routes.transaction_routes import tx_bp
from backend.routes.budget_routes import budget_bp
from backend.routes.dashboard_routes import dashboard_bp
from backend.routes.goals_routes import goals_bp
from backend.routes.subscription_routes import subs_bp
from backend.routes.mobile_routes import mobile_bp
from backend.routes.ai_routes import ai_bp
from backend.routes.settings_routes import settings_bp


def create_app(config_overrides=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if config_overrides:
        app.config.update(config_overrides)

    app.config['SESSION_COOKIE_HTTPONLY'] = True
    app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
    app.config['SESSION_COOKIE_SECURE'] = app.config.get('HTTPS_ONLY_COOKIES', False)

    # Configure CORS for Vercel frontend and Expo mobile/web clients
    CORS(
        app,
        resources={r"/api/*": {"origins": app.config.get('CORS_ORIGINS', ['*'])}},
        supports_credentials=True,
        allow_headers=['Content-Type', 'Authorization', 'X-CSRF-Token'],
        methods=['GET', 'POST', 'PUT', 'DELETE', 'OPTIONS'],
    )

    # Structured non-sensitive request logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s %(levelname)s %(name)s %(message)s'
    )
    req_logger = logging.getLogger('spendwise.http')
    app.teardown_appcontext(close_db)

    # Initialize & migrate database safely
    init_and_migrate_db(
        db_path=app.config['DATABASE_PATH'],
        db_url=app.config.get('DATABASE_URL', '')
    )

    # Register modular blueprints
    for bp in (auth_bp, tx_bp, budget_bp, dashboard_bp, goals_bp, subs_bp, mobile_bp, ai_bp, settings_bp):
        app.register_blueprint(bp)

    @app.before_request
    def start_timer():
        g._req_start = time.monotonic()

    @app.after_request
    def apply_security_headers_and_log(response):
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        if hasattr(g, '_req_start'):
            ms = round((time.monotonic() - g._req_start) * 1000, 1)
            req_logger.info('%s %s %s %sms', request.method, request.path, response.status_code, ms)
        return response

    @app.route('/api/health', methods=['GET'])
    def health_check():
        """Production health check endpoint (never exposes secrets or connection strings)."""
        backend_type = 'postgresql' if is_postgres_configured() else 'sqlite'
        try:
            db = get_db()
            db.execute('SELECT 1').fetchone()
            return jsonify({
                'status': 'ok',
                'database': 'connected',
                'backend': backend_type,
            }), 200
        except Exception:
            req_logger.exception('Health check database error')
            return jsonify({
                'status': 'degraded',
                'database': 'error',
                'backend': backend_type,
            }), 503

    @app.route('/')
    def home():
        uid = get_current_user_id()
        csrf = get_csrf_token()
        return render_template(
            'index.html',
            is_authenticated=bool(uid),
            csrf_token=csrf,
            categories=app.config['CATEGORIES'],
            payment_methods=app.config['PAYMENT_METHODS']
        )

    # Legacy form endpoints preserved for backward compatibility
    @app.route('/add', methods=['POST'])
    @login_required
    def legacy_add():
        uid = get_current_user_id()
        name = (request.form.get('name') or '').strip()
        raw_cat = (request.form.get('category') or 'Expense').strip()
        try:
            amount = float(request.form.get('amount', 0))
        except ValueError:
            return redirect('/')
        if name and amount > 0:
            tx_type = 'income' if raw_cat.lower() == 'income' else 'expense'
            mapped_cat = suggest_category(name, '', tx_type)
            now = datetime.now(timezone.utc).isoformat()
            db = get_db()
            db.execute(
                '''INSERT INTO transactions
                   (user_id, uuid, description, amount, transaction_type, category,
                    payment_method, merchant, notes, transaction_date, created_at, updated_at, source)
                   VALUES (?, ?, ?, ?, ?, ?, 'Cash', '', '', ?, ?, ?, 'Manual')''',
                (uid, str(uuid.uuid4()), name, amount, tx_type, mapped_cat, date.today().isoformat(), now, now)
            )
            db.commit()
        return redirect('/')

    @app.route('/set_budget', methods=['POST'])
    @login_required
    def legacy_set_budget():
        uid = get_current_user_id()
        try:
            amount = float(request.form.get('budget', 0))
        except ValueError:
            return redirect('/')
        if amount > 0:
            now = datetime.now(timezone.utc).isoformat()
            month = date.today().strftime('%Y-%m')
            db = get_db()
            db.execute(
                '''INSERT INTO budgets (user_id, month, amount, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(user_id, month) DO UPDATE SET amount = excluded.amount, updated_at = excluded.updated_at''',
                (uid, month, amount, now, now)
            )
            db.commit()
        return redirect('/')

    @app.errorhandler(404)
    def not_found(e):
        if request.path.startswith('/api/'):
            return jsonify({'error': 'Resource not found.'}), 404
        return render_template('index.html', is_authenticated=bool(get_current_user_id()),
                               csrf_token=get_csrf_token(),
                               categories=app.config['CATEGORIES'],
                               payment_methods=app.config['PAYMENT_METHODS']), 404

    @app.errorhandler(500)
    def server_error(e):
        if request.path.startswith('/api/'):
            return jsonify({'error': 'An internal error occurred.'}), 500
        return 'Internal Server Error', 500

    return app


app = create_app()

if __name__ == '__main__':
    debug_mode = os.environ.get('FLASK_DEBUG', '1') == '1'
    port = int(os.environ.get('PORT', '5000'))
    app.run(host='0.0.0.0', port=port, debug=debug_mode)
