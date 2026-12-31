import uuid
from datetime import datetime, date, timezone
from flask import Blueprint, request, jsonify, Response, current_app
from ..db import get_db
from ..security import login_required, get_current_user_id
from ..categorizer import suggest_category
from ..analytics_engine import generate_transactions_csv

tx_bp = Blueprint('transactions', __name__)


@tx_bp.route('/api/transactions', methods=['GET'])
@login_required
def list_transactions():
    uid = get_current_user_id()
    q = (request.args.get('q') or '').strip()
    category = (request.args.get('category') or '').strip()
    tx_type = (request.args.get('type') or '').strip()
    payment_method = (request.args.get('payment_method') or '').strip()
    date_from = (request.args.get('date_from') or '').strip()
    date_to = (request.args.get('date_to') or '').strip()

    sql = '''SELECT id, uuid, description, amount, transaction_type, category,
                    payment_method, merchant, notes, transaction_date, created_at,
                    updated_at, source, reference_id
             FROM transactions WHERE user_id = ? AND is_deleted = 0'''
    params = [uid]

    if q:
        sql += ' AND (LOWER(description) LIKE ? OR LOWER(merchant) LIKE ? OR LOWER(notes) LIKE ?)'
        like = f'%{q.lower()}%'
        params.extend([like, like, like])
    if category and category != 'All':
        sql += ' AND category = ?'
        params.append(category)
    if tx_type and tx_type in ('income', 'expense'):
        sql += ' AND transaction_type = ?'
        params.append(tx_type)
    if payment_method and payment_method != 'All':
        sql += ' AND payment_method = ?'
        params.append(payment_method)
    if date_from:
        sql += ' AND transaction_date >= ?'
        params.append(date_from)
    if date_to:
        sql += ' AND transaction_date <= ?'
        params.append(date_to)

    sql += ' ORDER BY transaction_date DESC, id DESC'
    db = get_db()
    rows = db.execute(sql, params).fetchall()
    return jsonify({'transactions': [dict(r) for r in rows]}), 200


@tx_bp.route('/api/transactions', methods=['POST'])
@login_required
def create_transaction():
    uid = get_current_user_id()
    data = request.get_json(silent=True) or {}

    description = (data.get('description') or '').strip()
    merchant = (data.get('merchant') or '').strip()
    tx_type = (data.get('transaction_type') or 'expense').strip().lower()
    if tx_type not in ('income', 'expense'):
        return jsonify({'error': 'Invalid transaction_type. Must be income or expense.'}), 400

    try:
        amount = float(data.get('amount', 0))
    except (TypeError, ValueError):
        return jsonify({'error': 'Amount must be a valid number.'}), 400
    if amount <= 0:
        return jsonify({'error': 'Amount must be greater than zero.'}), 400

    if not description and not merchant:
        return jsonify({'error': 'Description or merchant is required.'}), 400
    description = description or merchant

    category = (data.get('category') or '').strip()
    if not category or category == 'Auto':
        category = suggest_category(description, merchant, tx_type)

    payment_method = (data.get('payment_method') or 'UPI').strip()
    notes = (data.get('notes') or '').strip()
    tx_date = (data.get('transaction_date') or date.today().isoformat())[:10]
    source = (data.get('source') or 'Manual').strip()
    if source not in current_app.config['SOURCES']:
        source = 'Manual'
    reference_id = (data.get('reference_id') or '').strip()
    tx_uuid = (data.get('uuid') or str(uuid.uuid4())).strip()
    now = datetime.now(timezone.utc).isoformat()

    db = get_db()
    new_id = db.insert_returning_id(
        '''INSERT INTO transactions
           (user_id, uuid, description, amount, transaction_type, category,
            payment_method, merchant, notes, transaction_date, created_at,
            updated_at, source, reference_id)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
        (uid, tx_uuid, description, amount, tx_type, category, payment_method,
         merchant, notes, tx_date, now, now, source, reference_id)
    )
    db.commit()
    row = db.execute('SELECT * FROM transactions WHERE id = ?', (new_id,)).fetchone()
    return jsonify({'transaction': dict(row)}), 201


@tx_bp.route('/api/transactions/<int:tx_id>', methods=['PUT'])
@login_required
def update_transaction(tx_id):
    uid = get_current_user_id()
    db = get_db()
    existing = db.execute(
        'SELECT * FROM transactions WHERE id = ? AND user_id = ? AND is_deleted = 0',
        (tx_id, uid)
    ).fetchone()
    if not existing:
        return jsonify({'error': 'Transaction not found.'}), 404

    data = request.get_json(silent=True) or {}
    description = (data.get('description') or existing['description']).strip()
    merchant = (data.get('merchant') if 'merchant' in data else existing['merchant']).strip()
    tx_type = (data.get('transaction_type') or existing['transaction_type']).strip().lower()
    if tx_type not in ('income', 'expense'):
        return jsonify({'error': 'Invalid transaction_type.'}), 400

    try:
        amount = float(data.get('amount', existing['amount']))
    except (TypeError, ValueError):
        return jsonify({'error': 'Invalid amount.'}), 400
    if amount <= 0:
        return jsonify({'error': 'Amount must be greater than zero.'}), 400

    category = (data.get('category') or existing['category']).strip()
    payment_method = (data.get('payment_method') or existing['payment_method']).strip()
    notes = (data.get('notes') if 'notes' in data else existing['notes']).strip()
    tx_date = (data.get('transaction_date') or existing['transaction_date'])[:10]
    now = datetime.now(timezone.utc).isoformat()

    db.execute(
        '''UPDATE transactions
           SET description = ?, amount = ?, transaction_type = ?, category = ?,
               payment_method = ?, merchant = ?, notes = ?, transaction_date = ?, updated_at = ?
           WHERE id = ? AND user_id = ?''',
        (description, amount, tx_type, category, payment_method, merchant,
         notes, tx_date, now, tx_id, uid)
    )
    db.commit()
    row = db.execute('SELECT * FROM transactions WHERE id = ?', (tx_id,)).fetchone()
    return jsonify({'transaction': dict(row)}), 200


@tx_bp.route('/api/transactions/<int:tx_id>', methods=['DELETE'])
@login_required
def delete_transaction(tx_id):
    uid = get_current_user_id()
    db = get_db()
    now = datetime.now(timezone.utc).isoformat()
    cur = db.execute(
        'UPDATE transactions SET is_deleted = 1, updated_at = ? WHERE id = ? AND user_id = ? AND is_deleted = 0',
        (now, tx_id, uid)
    )
    db.commit()
    if cur.rowcount == 0:
        return jsonify({'error': 'Transaction not found.'}), 404
    return jsonify({'message': 'Transaction deleted.'}), 200


@tx_bp.route('/api/transactions/suggest-category', methods=['POST'])
@login_required
def suggest_tx_category():
    data = request.get_json(silent=True) or {}
    cat = suggest_category(
        data.get('description', ''),
        data.get('merchant', ''),
        data.get('transaction_type', 'expense')
    )
    return jsonify({'suggested_category': cat}), 200


@tx_bp.route('/api/transactions/export/csv', methods=['GET'])
@login_required
def export_csv():
    uid = get_current_user_id()
    db = get_db()
    rows = db.execute(
        'SELECT * FROM transactions WHERE user_id = ? AND is_deleted = 0 ORDER BY transaction_date DESC',
        (uid,)
    ).fetchall()
    csv_data = generate_transactions_csv(rows)
    return Response(
        csv_data,
        mimetype='text/csv',
        headers={'Content-Disposition': 'attachment; filename=spendwise_transactions.csv'}
    )
