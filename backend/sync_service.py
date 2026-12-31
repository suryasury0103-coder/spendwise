import json
import base64
import hashlib
from datetime import datetime, timezone
from cryptography.fernet import Fernet
from flask import current_app


def _derive_fernet_key(secret: str) -> bytes:
    digest = hashlib.sha256(secret.encode('utf-8')).digest()
    return base64.urlsafe_b64encode(digest)


def export_user_data_dict(conn, user_id: int) -> dict:
    """Collect all user-owned financial data for export or encrypted backup."""
    user = conn.execute(
        'SELECT id, username, email, full_name, created_at FROM users WHERE id = ?',
        (user_id,)
    ).fetchone()
    transactions = [dict(r) for r in conn.execute(
        'SELECT * FROM transactions WHERE user_id = ? AND is_deleted = 0 ORDER BY transaction_date DESC',
        (user_id,)
    ).fetchall()]
    budgets = [dict(r) for r in conn.execute(
        'SELECT * FROM budgets WHERE user_id = ?', (user_id,)
    ).fetchall()]
    category_budgets = [dict(r) for r in conn.execute(
        'SELECT * FROM category_budgets WHERE user_id = ?', (user_id,)
    ).fetchall()]
    goals = [dict(r) for r in conn.execute(
        'SELECT * FROM savings_goals WHERE user_id = ?', (user_id,)
    ).fetchall()]
    subscriptions = [dict(r) for r in conn.execute(
        'SELECT * FROM subscriptions WHERE user_id = ?', (user_id,)
    ).fetchall()]
    settings = conn.execute(
        'SELECT * FROM user_settings WHERE user_id = ?', (user_id,)
    ).fetchone()

    return {
        'exported_at': datetime.now(timezone.utc).isoformat(),
        'user': dict(user) if user else {},
        'transactions': transactions,
        'budgets': budgets,
        'category_budgets': category_budgets,
        'savings_goals': goals,
        'subscriptions': subscriptions,
        'settings': dict(settings) if settings else {},
    }


def encrypt_backup_payload(data: dict, passphrase: str = None) -> bytes:
    """Encrypt backup JSON using Fernet (AES-128-CBC + HMAC-SHA256)."""
    key_cfg = current_app.config.get('BACKUP_ENCRYPTION_KEY')
    if passphrase:
        key = _derive_fernet_key(passphrase)
    elif key_cfg:
        key = key_cfg.encode('utf-8')
    else:
        key = _derive_fernet_key(current_app.config['SECRET_KEY'])
    f = Fernet(key)
    return f.encrypt(json.dumps(data, default=str).encode('utf-8'))


def sync_transactions_batch(conn, user_id: int, device_id: str, incoming: list, last_sync_at: str = None):
    """
    Conflict-safe bidirectional transaction sync using UUIDs and updated_at timestamps.
    Respects user's cloud_sync_enabled setting.
    """
    settings = conn.execute(
        'SELECT cloud_sync_enabled FROM user_settings WHERE user_id = ?',
        (user_id,)
    ).fetchone()
    if settings and not settings['cloud_sync_enabled']:
        return {'synced': False, 'reason': 'Cloud synchronization is disabled by user.'}

    now = datetime.now(timezone.utc).isoformat()
    applied = 0
    skipped = 0

    for item in incoming or []:
        tx_uuid = (item.get('uuid') or '').strip()
        if not tx_uuid:
            skipped += 1
            continue

        existing = conn.execute(
            'SELECT id, updated_at FROM transactions WHERE uuid = ? AND user_id = ?',
            (tx_uuid, user_id)
        ).fetchone()

        item_updated = item.get('updated_at') or now
        if existing:
            if item_updated > existing['updated_at']:
                conn.execute(
                    '''UPDATE transactions
                       SET description = ?, amount = ?, transaction_type = ?, category = ?,
                           payment_method = ?, merchant = ?, notes = ?, transaction_date = ?,
                           updated_at = ?, is_deleted = ?, sync_status = 'synced'
                       WHERE id = ? AND user_id = ?''',
                    (
                        item.get('description', 'Transaction'),
                        float(item.get('amount', 0)),
                        item.get('transaction_type', 'expense'),
                        item.get('category', 'Other'),
                        item.get('payment_method', 'UPI'),
                        item.get('merchant', ''),
                        item.get('notes', ''),
                        item.get('transaction_date', now[:10]),
                        item_updated,
                        int(item.get('is_deleted', 0)),
                        existing['id'],
                        user_id,
                    )
                )
                applied += 1
            else:
                skipped += 1
        else:
            amt = float(item.get('amount', 0))
            if amt <= 0:
                skipped += 1
                continue
            conn.execute(
                '''INSERT INTO transactions
                   (user_id, uuid, description, amount, transaction_type, category,
                    payment_method, merchant, notes, transaction_date, created_at,
                    updated_at, source, reference_id, is_deleted, sync_status)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'synced')''',
                (
                    user_id,
                    tx_uuid,
                    item.get('description', 'Transaction'),
                    amt,
                    item.get('transaction_type', 'expense'),
                    item.get('category', 'Other'),
                    item.get('payment_method', 'UPI'),
                    item.get('merchant', ''),
                    item.get('notes', ''),
                    item.get('transaction_date', now[:10]),
                    item.get('created_at', now),
                    item_updated,
                    item.get('source', 'Notification'),
                    item.get('reference_id', ''),
                    int(item.get('is_deleted', 0)),
                )
            )
            applied += 1

    # Fetch server changes since last_sync_at
    if last_sync_at:
        server_changes = [dict(r) for r in conn.execute(
            'SELECT * FROM transactions WHERE user_id = ? AND updated_at > ? ORDER BY updated_at ASC',
            (user_id, last_sync_at)
        ).fetchall()]
    else:
        server_changes = [dict(r) for r in conn.execute(
            'SELECT * FROM transactions WHERE user_id = ? ORDER BY updated_at ASC',
            (user_id,)
        ).fetchall()]

    conn.execute(
        '''INSERT INTO sync_records (user_id, device_id, last_sync_at, status, records_synced, details)
           VALUES (?, ?, ?, 'success', ?, ?)''',
        (user_id, device_id[:64], now, applied, f"Applied {applied}, skipped {skipped}")
    )
    conn.commit()

    return {
        'synced': True,
        'server_time': now,
        'applied': applied,
        'skipped': skipped,
        'server_changes': server_changes,
    }
