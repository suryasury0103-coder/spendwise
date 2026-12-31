from datetime import date, datetime, timezone
from flask import Blueprint, request, jsonify
from ..db import get_db
from ..security import login_required, get_current_user_id

goals_bp = Blueprint('goals', __name__)


def _serialize_goal(row):
    item = dict(row)
    target = float(item['target_amount'])
    current = float(item['current_amount'])
    progress = min((current / target * 100.0), 100.0) if target > 0 else 0.0
    remaining = max(target - current, 0.0)

    # Calculate recommended monthly savings until target_date
    try:
        t_date = datetime.strptime(item['target_date'][:10], '%Y-%m-%d').date()
        today = date.today()
        months_left = max((t_date.year - today.year) * 12 + (t_date.month - today.month), 1)
    except ValueError:
        months_left = 1

    recommended_monthly = round(remaining / months_left, 2) if remaining > 0 else 0.0
    item['progress_percentage'] = round(progress, 1)
    item['remaining_amount'] = round(remaining, 2)
    item['recommended_monthly_savings'] = recommended_monthly
    return item


@goals_bp.route('/api/goals', methods=['GET'])
@login_required
def list_goals():
    uid = get_current_user_id()
    db = get_db()
    rows = db.execute(
        'SELECT * FROM savings_goals WHERE user_id = ? ORDER BY target_date ASC',
        (uid,)
    ).fetchall()
    return jsonify({'goals': [_serialize_goal(r) for r in rows]}), 200


@goals_bp.route('/api/goals', methods=['POST'])
@login_required
def create_goal():
    uid = get_current_user_id()
    data = request.get_json(silent=True) or {}
    name = (data.get('name') or '').strip()
    target_date = (data.get('target_date') or '').strip()
    if not name or not target_date:
        return jsonify({'error': 'Goal name and target date are required.'}), 400
    try:
        target_amount = float(data.get('target_amount', 0))
        current_amount = float(data.get('current_amount', 0))
    except (TypeError, ValueError):
        return jsonify({'error': 'Amounts must be valid numbers.'}), 400
    if target_amount <= 0 or current_amount < 0:
        return jsonify({'error': 'Target amount must be positive and current savings non-negative.'}), 400

    now = datetime.now(timezone.utc).isoformat()
    db = get_db()
    new_id = db.insert_returning_id(
        '''INSERT INTO savings_goals (user_id, name, target_amount, current_amount, target_date, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)''',
        (uid, name, target_amount, current_amount, target_date[:10], now, now)
    )
    db.commit()
    row = db.execute('SELECT * FROM savings_goals WHERE id = ?', (new_id,)).fetchone()
    return jsonify({'goal': _serialize_goal(row)}), 201


@goals_bp.route('/api/goals/<int:goal_id>', methods=['PUT'])
@login_required
def update_goal(goal_id):
    uid = get_current_user_id()
    db = get_db()
    existing = db.execute('SELECT * FROM savings_goals WHERE id = ? AND user_id = ?', (goal_id, uid)).fetchone()
    if not existing:
        return jsonify({'error': 'Goal not found.'}), 404

    data = request.get_json(silent=True) or {}
    name = (data.get('name') or existing['name']).strip()
    target_date = (data.get('target_date') or existing['target_date'])[:10]
    try:
        target_amount = float(data.get('target_amount', existing['target_amount']))
        current_amount = float(data.get('current_amount', existing['current_amount']))
        if 'add_amount' in data:
            current_amount += float(data['add_amount'])
    except (TypeError, ValueError):
        return jsonify({'error': 'Invalid amount.'}), 400

    if target_amount <= 0 or current_amount < 0:
        return jsonify({'error': 'Invalid goal amounts.'}), 400

    now = datetime.now(timezone.utc).isoformat()
    db.execute(
        '''UPDATE savings_goals
           SET name = ?, target_amount = ?, current_amount = ?, target_date = ?, updated_at = ?
           WHERE id = ? AND user_id = ?''',
        (name, target_amount, current_amount, target_date, now, goal_id, uid)
    )
    db.commit()
    row = db.execute('SELECT * FROM savings_goals WHERE id = ?', (goal_id,)).fetchone()
    return jsonify({'goal': _serialize_goal(row)}), 200


@goals_bp.route('/api/goals/<int:goal_id>', methods=['DELETE'])
@login_required
def delete_goal(goal_id):
    uid = get_current_user_id()
    db = get_db()
    cur = db.execute('DELETE FROM savings_goals WHERE id = ? AND user_id = ?', (goal_id, uid))
    db.commit()
    if cur.rowcount == 0:
        return jsonify({'error': 'Goal not found.'}), 404
    return jsonify({'message': 'Goal deleted.'}), 200
