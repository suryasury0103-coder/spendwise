from datetime import date
from flask import Blueprint, request, jsonify, Response
from ..db import get_db
from ..security import login_required, get_current_user_id
from ..analytics_engine import (
    compute_dashboard_summary, compute_analytics_report,
    generate_transactions_csv, generate_analytics_pdf
)

dashboard_bp = Blueprint('dashboard', __name__)


@dashboard_bp.route('/api/dashboard', methods=['GET'])
@login_required
def get_dashboard():
    uid = get_current_user_id()
    month = (request.args.get('month') or date.today().strftime('%Y-%m')).strip()
    db = get_db()
    return jsonify(compute_dashboard_summary(db, uid, month)), 200


@dashboard_bp.route('/api/analytics', methods=['GET'])
@login_required
def get_analytics():
    uid = get_current_user_id()
    month = (request.args.get('month') or date.today().strftime('%Y-%m')).strip()
    db = get_db()
    return jsonify(compute_analytics_report(db, uid, month)), 200


@dashboard_bp.route('/api/analytics/export/csv', methods=['GET'])
@login_required
def export_analytics_csv():
    uid = get_current_user_id()
    db = get_db()
    rows = db.execute(
        'SELECT * FROM transactions WHERE user_id = ? AND is_deleted = 0 ORDER BY transaction_date DESC',
        (uid,)
    ).fetchall()
    return Response(
        generate_transactions_csv(rows),
        mimetype='text/csv',
        headers={'Content-Disposition': 'attachment; filename=spendwise_analytics.csv'}
    )


@dashboard_bp.route('/api/analytics/export/pdf', methods=['GET'])
@login_required
def export_analytics_pdf():
    uid = get_current_user_id()
    month = (request.args.get('month') or date.today().strftime('%Y-%m')).strip()
    db = get_db()
    user = db.execute('SELECT username FROM users WHERE id = ?', (uid,)).fetchone()
    report = compute_analytics_report(db, uid, month)
    pdf_bytes = generate_analytics_pdf(report, user['username'] if user else 'User')
    return Response(
        pdf_bytes,
        mimetype='application/pdf',
        headers={'Content-Disposition': f'attachment; filename=spendwise_report_{month}.pdf'}
    )
