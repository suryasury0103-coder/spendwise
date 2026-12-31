import os
import logging
import uuid
from datetime import date, datetime, timezone
from flask import Flask, render_template, request, redirect, jsonify
from backend.config import Config
from backend.db import close_db, get_db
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

    # Configure non-sensitive request logging
    logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(name)s: %(message)s')
    app.teardown_appcontext(close_db)

    # Initialize & migrate database safely
    init_and_migrate_db(app.config['DATABASE_PATH'])

    # Register modular blueprints
    for bp in (auth_bp, tx_bp, budget_bp, dashboard_bp, goals_bp, subs_bp, mobile_bp, ai_bp, settings_bp):
        app.register_blueprint(bp)

    @app.after_request
    def apply_security_headers(response):
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        return response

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
    app.run(debug=debug_mode)
