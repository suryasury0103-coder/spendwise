import uuid
from datetime import date, datetime, timezone
from flask import Blueprint, request, jsonify, Response
from ..db import get_db
from ..security import login_required, get_current_user_id
from ..categorizer import suggest_category, detect_duplicate_transaction
from ..sync_service import sync_transactions_batch, export_user_data_dict, encrypt_backup_payload

mobile_bp = Blueprint('mobile', __name__)


@mobile_bp.route('/api/mobile/transactions/review', methods=['POST'])
@login_required
def submit_for_review():
    """
    Receive structured notification fields (never raw notification text or credentials)
    from the Android companion app, suggest category, detect duplicates, and queue for review.
    """
    uid = get_current_user_id()
    data = request.get_json(silent=True) or {}

    app_name = (data.get('app_name') or 'UPI App').strip()
    merchant = (data.get('merchant') or '').strip()
    reference_id = (data.get('reference_id') or '').strip()
    tx_date = (data.get('transaction_date') or date.today().isoformat())[:10]
    tx_type = (data.get('transaction_type') or 'expense').strip().lower()
    if tx_type not in ('income', 'expense'):
        tx_type = 'expense'

    try:
        amount = float(data.get('amount', 0))
    except (TypeError, ValueError):
        return jsonify({'error': 'Invalid amount.'}), 400
    if amount <= 0:
        return jsonify({'error': 'Amount must be greater than zero.'}), 400

    db = get_db()
    # Respect income tracking opt-in
    settings = db.execute('SELECT income_notification_tracking, monitoring_paused FROM user_settings WHERE user_id = ?', (uid,)).fetchone()
    if settings and settings['monitoring_paused']:
        return jsonify({'error': 'Notification monitoring is paused by user.'}), 409
    if tx_type == 'income' and (not settings or not settings['income_notification_tracking']):
        return jsonify({'ignored': True, 'reason': 'Incoming payment tracking is disabled.'}), 200

    suggested_cat = (data.get('suggested_category') or '').strip() or suggest_category(merchant, merchant, tx_type)
    is_dup = detect_duplicate_transaction(db, uid, amount, merchant, tx_date, reference_id)
    now = datetime.now(timezone.utc).isoformat()

    pending_id = db.insert_returning_id(
        '''INSERT INTO pending_notifications
           (user_id, app_name, merchant, amount, reference_id, transaction_date,
            suggested_category, transaction_type, status, is_duplicate, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)''',
        (uid, app_name, merchant, amount, reference_id, tx_date, suggested_cat, tx_type, int(is_dup), now)
    )

    db.execute(
        '''INSERT INTO payment_integrations
           (user_id, app_name, is_enabled, last_detected_merchant, last_detected_amount, last_detected_at, updated_at)
           VALUES (?, ?, 1, ?, ?, ?, ?)
           ON CONFLICT(user_id, app_name) DO UPDATE SET
             last_detected_merchant = excluded.last_detected_merchant,
             last_detected_amount = excluded.last_detected_amount,
             last_detected_at = excluded.last_detected_at,
             updated_at = excluded.updated_at''',
        (uid, app_name, merchant, amount, now, now)
    )
    db.commit()

    row = db.execute('SELECT * FROM pending_notifications WHERE id = ?', (pending_id,)).fetchone()
    return jsonify({'review_item': dict(row)}), 201


@mobile_bp.route('/api/mobile/transactions/pending', methods=['GET'])
@login_required
def list_pending_reviews():
    uid = get_current_user_id()
    db = get_db()
    rows = db.execute(
        "SELECT * FROM pending_notifications WHERE user_id = ? AND status = 'pending' ORDER BY id DESC",
        (uid,)
    ).fetchall()
    return jsonify({'pending': [dict(r) for r in rows]}), 200


@mobile_bp.route('/api/mobile/transactions/confirm', methods=['POST'])
@login_required
def confirm_review():
    """Confirm a pending notification (or direct mobile confirmation) and save as a transaction."""
    uid = get_current_user_id()
    data = request.get_json(silent=True) or {}
    pending_id = data.get('pending_id')
    db = get_db()
    now = datetime.now(timezone.utc).isoformat()

    if pending_id:
        pending = db.execute(
            "SELECT * FROM pending_notifications WHERE id = ? AND user_id = ? AND status = 'pending'",
            (pending_id, uid)
        ).fetchone()
        if not pending:
            return jsonify({'error': 'Pending notification not found.'}), 404
        merchant = (data.get('merchant') or pending['merchant'] or pending['app_name']).strip()
        amount = float(data.get('amount', pending['amount']))
        category = (data.get('category') or pending['suggested_category'] or 'Other').strip()
        tx_date = (data.get('transaction_date') or pending['transaction_date'])[:10]
        tx_type = (data.get('transaction_type') or pending['transaction_type']).strip()
        app_name = pending['app_name']
        ref_id = pending['reference_id']
        db.execute("UPDATE pending_notifications SET status = 'confirmed' WHERE id = ?", (pending_id,))
    else:
        merchant = (data.get('merchant') or 'UPI Payment').strip()
        try:
            amount = float(data.get('amount', 0))
        except (TypeError, ValueError):
            return jsonify({'error': 'Invalid amount.'}), 400
        if amount <= 0:
            return jsonify({'error': 'Amount must be greater than zero.'}), 400
        tx_type = (data.get('transaction_type') or 'expense').strip().lower()
        category = (data.get('category') or suggest_category(merchant, merchant, tx_type)).strip()
        tx_date = (data.get('transaction_date') or date.today().isoformat())[:10]
        app_name = (data.get('app_name') or 'UPI').strip()
        ref_id = (data.get('reference_id') or '').strip()

    description = (data.get('description') or f"{merchant} ({app_name})").strip()
    notes = (data.get('notes') or f"Confirmed from {app_name} notification").strip()
    tx_uuid = (data.get('uuid') or str(uuid.uuid4())).strip()

    tx_id = db.insert_returning_id(
        '''INSERT INTO transactions
           (user_id, uuid, description, amount, transaction_type, category,
            payment_method, merchant, notes, transaction_date, created_at,
            updated_at, source, reference_id)
           VALUES (?, ?, ?, ?, ?, ?, 'UPI', ?, ?, ?, ?, ?, 'Notification', ?)''',
        (uid, tx_uuid, description, amount, tx_type, category, merchant,
         notes, tx_date, now, now, ref_id)
    )
    db.commit()
    tx = db.execute('SELECT * FROM transactions WHERE id = ?', (tx_id,)).fetchone()
    return jsonify({'transaction': dict(tx)}), 201


@mobile_bp.route('/api/mobile/transactions/reject', methods=['POST'])
@login_required
def reject_review():
    uid = get_current_user_id()
    data = request.get_json(silent=True) or {}
    pending_id = data.get('pending_id')
    if not pending_id:
        return jsonify({'error': 'pending_id is required.'}), 400
    db = get_db()
    cur = db.execute(
        "UPDATE pending_notifications SET status = 'rejected' WHERE id = ? AND user_id = ? AND status = 'pending'",
        (pending_id, uid)
    )
    db.commit()
    if cur.rowcount == 0:
        return jsonify({'error': 'Pending notification not found.'}), 404
    return jsonify({'message': 'Notification rejected.'}), 200


@mobile_bp.route('/api/mobile/status', methods=['GET', 'PUT'])
@login_required
def integration_status():
    uid = get_current_user_id()
    db = get_db()
    now = datetime.now(timezone.utc).isoformat()

    if request.method == 'PUT':
        data = request.get_json(silent=True) or {}
        if 'monitoring_paused' in data:
            db.execute(
                'UPDATE user_settings SET monitoring_paused = ?, updated_at = ? WHERE user_id = ?',
                (int(bool(data['monitoring_paused'])), now, uid)
            )
        if 'income_notification_tracking' in data:
            db.execute(
                'UPDATE user_settings SET income_notification_tracking = ?, updated_at = ? WHERE user_id = ?',
                (int(bool(data['income_notification_tracking'])), now, uid)
            )
        if 'app_name' in data and 'is_enabled' in data:
            db.execute(
                'UPDATE payment_integrations SET is_enabled = ?, updated_at = ? WHERE user_id = ? AND app_name = ?',
                (int(bool(data['is_enabled'])), now, uid, data['app_name'])
            )
        if data.get('disconnect'):
            db.execute('UPDATE payment_integrations SET is_enabled = 0, updated_at = ? WHERE user_id = ?', (now, uid))
            db.execute('UPDATE user_settings SET monitoring_paused = 1, updated_at = ? WHERE user_id = ?', (now, uid))
        db.commit()

    apps = [dict(r) for r in db.execute(
        'SELECT * FROM payment_integrations WHERE user_id = ? ORDER BY id ASC', (uid,)
    ).fetchall()]
    settings = db.execute(
        'SELECT monitoring_paused, income_notification_tracking, biometric_lock_enabled FROM user_settings WHERE user_id = ?',
        (uid,)
    ).fetchone()
    last_tx = db.execute(
        "SELECT id, description, merchant, amount, transaction_date, source FROM transactions WHERE user_id = ? AND source = 'Notification' AND is_deleted = 0 ORDER BY id DESC LIMIT 1",
        (uid,)
    ).fetchone()

    return jsonify({
        'apps': apps,
        'settings': dict(settings) if settings else {},
        'last_detected_transaction': dict(last_tx) if last_tx else None,
    }), 200


@mobile_bp.route('/api/sync', methods=['POST'])
@login_required
def sync_data():
    uid = get_current_user_id()
    data = request.get_json(silent=True) or {}
    device_id = (data.get('device_id') or 'android-device').strip()
    incoming = data.get('transactions') or []
    last_sync_at = data.get('last_sync_at')
    db = get_db()
    result = sync_transactions_batch(db, uid, device_id, incoming, last_sync_at)
    status_code = 200 if result.get('synced') else 409
    return jsonify(result), status_code


@mobile_bp.route('/api/sync/backup', methods=['GET'])
@login_required
def download_encrypted_backup():
    uid = get_current_user_id()
    passphrase = request.args.get('passphrase')
    db = get_db()
    payload = export_user_data_dict(db, uid)
    encrypted = encrypt_backup_payload(payload, passphrase=passphrase)
    return Response(
        encrypted,
        mimetype='application/octet-stream',
        headers={'Content-Disposition': 'attachment; filename=spendwise_backup.enc'}
    )
