import json
from datetime import datetime, timezone
from flask import Blueprint, request, jsonify, Response, session
from ..db import get_db
from ..security import login_required, get_current_user_id
from ..sync_service import export_user_data_dict

settings_bp = Blueprint('settings', __name__)


@settings_bp.route('/api/settings', methods=['GET', 'PUT'])
@login_required
def user_settings():
    uid = get_current_user_id()
    db = get_db()
    if request.method == 'PUT':
        data = request.get_json(silent=True) or {}
        now = datetime.now(timezone.utc).isoformat()
        existing = db.execute('SELECT * FROM user_settings WHERE user_id = ?', (uid,)).fetchone()
        currency = (data.get('currency') or (existing['currency'] if existing else 'INR')).strip()
        ai_enabled = int(bool(data.get('ai_enabled', existing['ai_enabled'] if existing else 1)))
        ai_provider = (data.get('ai_provider') or (existing['ai_provider'] if existing else 'local')).strip()
        cloud_sync = int(bool(data.get('cloud_sync_enabled', existing['cloud_sync_enabled'] if existing else 1)))
        biometric = int(bool(data.get('biometric_lock_enabled', existing['biometric_lock_enabled'] if existing else 0)))
        inc_track = int(bool(data.get('income_notification_tracking', existing['income_notification_tracking'] if existing else 0)))
        paused = int(bool(data.get('monitoring_paused', existing['monitoring_paused'] if existing else 0)))

        db.execute(
            '''INSERT INTO user_settings
               (user_id, currency, ai_enabled, ai_provider, cloud_sync_enabled,
                biometric_lock_enabled, income_notification_tracking, monitoring_paused, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET
                 currency = excluded.currency,
                 ai_enabled = excluded.ai_enabled,
                 ai_provider = excluded.ai_provider,
                 cloud_sync_enabled = excluded.cloud_sync_enabled,
                 biometric_lock_enabled = excluded.biometric_lock_enabled,
                 income_notification_tracking = excluded.income_notification_tracking,
                 monitoring_paused = excluded.monitoring_paused,
                 updated_at = excluded.updated_at''',
            (uid, currency, ai_enabled, ai_provider, cloud_sync, biometric, inc_track, paused, now)
        )
        db.commit()

    row = db.execute('SELECT * FROM user_settings WHERE user_id = ?', (uid,)).fetchone()
    user = db.execute('SELECT id, username, email, full_name, created_at FROM users WHERE id = ?', (uid,)).fetchone()
    return jsonify({
        'settings': dict(row) if row else {},
        'user': dict(user) if user else {},
    }), 200


@settings_bp.route('/api/privacy/export', methods=['GET'])
@login_required
def export_all_data():
    uid = get_current_user_id()
    db = get_db()
    data = export_user_data_dict(db, uid)
    return Response(
        json.dumps(data, indent=2, default=str),
        mimetype='application/json',
        headers={'Content-Disposition': 'attachment; filename=spendwise_data_export.json'}
    )


@settings_bp.route('/api/privacy/delete-records', methods=['POST'])
@login_required
def delete_all_records():
    uid = get_current_user_id()
    db = get_db()
    for tbl in ('transactions', 'budgets', 'category_budgets', 'savings_goals', 'subscriptions', 'pending_notifications', 'sync_records'):
        db.execute(f'DELETE FROM {tbl} WHERE user_id = ?', (uid,))
    db.commit()
    return jsonify({'message': 'All financial records have been permanently deleted.'}), 200


@settings_bp.route('/api/privacy/delete-account', methods=['POST'])
@login_required
def delete_account():
    uid = get_current_user_id()
    db = get_db()
    db.execute('DELETE FROM users WHERE id = ?', (uid,))
    db.commit()
    session.clear()
    return jsonify({'message': 'Account and all associated data permanently deleted.'}), 200
