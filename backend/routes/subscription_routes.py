from datetime import date, datetime, timedelta, timezone
from flask import Blueprint, request, jsonify
from ..db import get_db
from ..security import login_required, get_current_user_id

subs_bp = Blueprint('subscriptions', __name__)


@subs_bp.route('/api/subscriptions', methods=['GET'])
@login_required
def list_subscriptions():
    uid = get_current_user_id()
    db = get_db()
    rows = db.execute(
        'SELECT * FROM subscriptions WHERE user_id = ? ORDER BY next_payment_date ASC',
        (uid,)
    ).fetchall()
    today = date.today()
    soon_cutoff = (today + timedelta(days=7)).isoformat()
    items = []
    upcoming = []
    monthly_total = 0.0

    for r in rows:
        item = dict(r)
        is_due_soon = bool(item['is_active'] and item['next_payment_date'] <= soon_cutoff)
        item['due_soon'] = is_due_soon
        items.append(item)
        if is_due_soon:
            upcoming.append(item)
        if item['is_active']:
            amt = float(item['amount'])
            freq = item['frequency']
            if freq == 'weekly':
                monthly_total += amt * 4.33
            elif freq == 'monthly':
                monthly_total += amt
            elif freq == 'quarterly':
                monthly_total += amt / 3.0
            elif freq == 'yearly':
                monthly_total += amt / 12.0

    return jsonify({
        'subscriptions': items,
        'upcoming_reminders': upcoming,
        'estimated_monthly_total': round(monthly_total, 2),
    }), 200


@subs_bp.route('/api/subscriptions', methods=['POST'])
@login_required
def create_subscription():
    uid = get_current_user_id()
    data = request.get_json(silent=True) or {}
    name = (data.get('name') or '').strip()
    frequency = (data.get('frequency') or 'monthly').strip().lower()
    next_date = (data.get('next_payment_date') or date.today().isoformat())[:10]
    category = (data.get('category') or 'Bills').strip()
    notes = (data.get('notes') or '').strip()

    if not name:
        return jsonify({'error': 'Subscription name is required.'}), 400
    if frequency not in ('weekly', 'monthly', 'quarterly', 'yearly'):
        return jsonify({'error': 'Invalid frequency.'}), 400
    try:
        amount = float(data.get('amount', 0))
    except (TypeError, ValueError):
        return jsonify({'error': 'Invalid amount.'}), 400
    if amount <= 0:
        return jsonify({'error': 'Amount must be greater than zero.'}), 400

    now = datetime.now(timezone.utc).isoformat()
    db = get_db()
    new_id = db.insert_returning_id(
        '''INSERT INTO subscriptions
           (user_id, name, amount, frequency, next_payment_date, category, is_active, notes, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?)''',
        (uid, name, amount, frequency, next_date, category, notes, now, now)
    )
    db.commit()
    row = db.execute('SELECT * FROM subscriptions WHERE id = ?', (new_id,)).fetchone()
    return jsonify({'subscription': dict(row)}), 201


@subs_bp.route('/api/subscriptions/<int:sub_id>', methods=['PUT'])
@login_required
def update_subscription(sub_id):
    uid = get_current_user_id()
    db = get_db()
    existing = db.execute('SELECT * FROM subscriptions WHERE id = ? AND user_id = ?', (sub_id, uid)).fetchone()
    if not existing:
        return jsonify({'error': 'Subscription not found.'}), 404

    data = request.get_json(silent=True) or {}
    name = (data.get('name') or existing['name']).strip()
    frequency = (data.get('frequency') or existing['frequency']).strip().lower()
    next_date = (data.get('next_payment_date') or existing['next_payment_date'])[:10]
    category = (data.get('category') or existing['category']).strip()
    is_active = int(bool(data.get('is_active', existing['is_active'])))
    notes = (data.get('notes') if 'notes' in data else existing['notes']).strip()
    amount = float(data.get('amount', existing['amount']))

    now = datetime.now(timezone.utc).isoformat()
    db.execute(
        '''UPDATE subscriptions
           SET name = ?, amount = ?, frequency = ?, next_payment_date = ?, category = ?,
               is_active = ?, notes = ?, updated_at = ?
           WHERE id = ? AND user_id = ?''',
        (name, amount, frequency, next_date, category, is_active, notes, now, sub_id, uid)
    )
    db.commit()
    row = db.execute('SELECT * FROM subscriptions WHERE id = ?', (sub_id,)).fetchone()
    return jsonify({'subscription': dict(row)}), 200


@subs_bp.route('/api/subscriptions/<int:sub_id>', methods=['DELETE'])
@login_required
def delete_subscription(sub_id):
    uid = get_current_user_id()
    db = get_db()
    cur = db.execute('DELETE FROM subscriptions WHERE id = ? AND user_id = ?', (sub_id, uid))
    db.commit()
    if cur.rowcount == 0:
        return jsonify({'error': 'Subscription not found.'}), 404
    return jsonify({'message': 'Subscription deleted.'}), 200
