from datetime import date, datetime, timezone
from flask import Blueprint, request, jsonify
from ..db import get_db
from ..security import login_required, get_current_user_id
from ..analytics_engine import compute_dashboard_summary

budget_bp = Blueprint('budgets', __name__)


@budget_bp.route('/api/budgets', methods=['GET'])
@login_required
def get_budgets():
    uid = get_current_user_id()
    month = (request.args.get('month') or date.today().strftime('%Y-%m')).strip()
    db = get_db()

    summary = compute_dashboard_summary(db, uid, month)

    cat_budgets = db.execute(
        'SELECT id, category, amount, month FROM category_budgets WHERE user_id = ? AND month = ? ORDER BY category ASC',
        (uid, month)
    ).fetchall()

    cat_spent_rows = db.execute(
        '''SELECT category, COALESCE(SUM(amount), 0) AS spent
           FROM transactions
           WHERE user_id = ? AND is_deleted = 0 AND transaction_type = 'expense' AND transaction_date LIKE ?
           GROUP BY category''',
        (uid, f'{month}%')
    ).fetchall()
    spent_map = {r['category']: float(r['spent']) for r in cat_spent_rows}

    cat_items = []
    for cb in cat_budgets:
        spent = spent_map.get(cb['category'], 0.0)
        amt = float(cb['amount'])
        pct = min((spent / amt * 100.0), 100.0) if amt > 0 else 0.0
        cat_items.append({
            'id': cb['id'],
            'category': cb['category'],
            'limit': amt,
            'spent': round(spent, 2),
            'remaining': round(amt - spent, 2),
            'percentage': round(pct, 1),
        })

    history = db.execute(
        'SELECT month, amount FROM budgets WHERE user_id = ? ORDER BY month DESC LIMIT 12',
        (uid,)
    ).fetchall()

    return jsonify({
        'month': month,
        'monthly_budget': summary['budget_amount'],
        'monthly_expenses': summary['monthly_expenses'],
        'remaining_budget': summary['remaining_budget'],
        'budget_percentage': summary['budget_percentage'],
        'daily_allowance': summary['daily_allowance'],
        'alert': summary['budget_alert'],
        'prediction': summary['prediction'],
        'category_budgets': cat_items,
        'history': [dict(h) for h in history],
    }), 200


@budget_bp.route('/api/budgets', methods=['POST'])
@login_required
def set_monthly_budget():
    uid = get_current_user_id()
    data = request.get_json(silent=True) or {}
    month = (data.get('month') or date.today().strftime('%Y-%m')).strip()
    try:
        amount = float(data.get('amount', 0))
    except (TypeError, ValueError):
        return jsonify({'error': 'Budget amount must be a valid number.'}), 400
    if amount <= 0:
        return jsonify({'error': 'Budget amount must be greater than zero.'}), 400

    now = datetime.now(timezone.utc).isoformat()
    db = get_db()
    db.execute(
        '''INSERT INTO budgets (user_id, month, amount, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?)
           ON CONFLICT(user_id, month) DO UPDATE SET amount = excluded.amount, updated_at = excluded.updated_at''',
        (uid, month, amount, now, now)
    )
    db.commit()
    return jsonify({'message': 'Monthly budget saved.', 'month': month, 'amount': amount}), 200


@budget_bp.route('/api/budgets/categories', methods=['POST'])
@login_required
def set_category_budget():
    uid = get_current_user_id()
    data = request.get_json(silent=True) or {}
    month = (data.get('month') or date.today().strftime('%Y-%m')).strip()
    category = (data.get('category') or '').strip()
    if not category:
        return jsonify({'error': 'Category is required.'}), 400
    try:
        amount = float(data.get('amount', 0))
    except (TypeError, ValueError):
        return jsonify({'error': 'Amount must be a valid number.'}), 400
    if amount <= 0:
        return jsonify({'error': 'Amount must be greater than zero.'}), 400

    now = datetime.now(timezone.utc).isoformat()
    db = get_db()
    db.execute(
        '''INSERT INTO category_budgets (user_id, month, category, amount, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?)
           ON CONFLICT(user_id, month, category) DO UPDATE SET amount = excluded.amount, updated_at = excluded.updated_at''',
        (uid, month, category, amount, now, now)
    )
    db.commit()
    return jsonify({'message': 'Category budget saved.'}), 200


@budget_bp.route('/api/budgets/categories/<int:cb_id>', methods=['DELETE'])
@login_required
def delete_category_budget(cb_id):
    uid = get_current_user_id()
    db = get_db()
    cur = db.execute('DELETE FROM category_budgets WHERE id = ? AND user_id = ?', (cb_id, uid))
    db.commit()
    if cur.rowcount == 0:
        return jsonify({'error': 'Category budget not found.'}), 404
    return jsonify({'message': 'Category budget removed.'}), 200
