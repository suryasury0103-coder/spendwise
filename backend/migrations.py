import os
import uuid
from datetime import datetime, timezone
from .db import get_db_connection

DEFAULT_CATEGORIES = [
    ('Food', 'expense', 'utensils', '#F97316'),
    ('Groceries', 'expense', 'shopping-cart', '#22C55E'),
    ('Shopping', 'expense', 'shopping-bag', '#EC4899'),
    ('Transport', 'expense', 'car', '#3B82F6'),
    ('Education', 'expense', 'graduation-cap', '#6366F1'),
    ('Entertainment', 'expense', 'film', '#A855F7'),
    ('Healthcare', 'expense', 'heart-pulse', '#EF4444'),
    ('Bills', 'expense', 'receipt', '#EAB308'),
    ('Rent', 'expense', 'home', '#14B8A6'),
    ('Salary', 'income', 'briefcase', '#10B981'),
    ('Freelance', 'income', 'laptop', '#22D3EE'),
    ('Investment', 'both', 'trending-up', '#8B5CF6'),
    ('Other', 'both', 'layers', '#94A3B8'),
]


def _table_exists(conn, table_name):
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,)
    ).fetchone()
    return row is not None


def _column_names(conn, table_name):
    return [row[1] for row in conn.execute(f"PRAGMA table_info({table_name})").fetchall()]


def init_and_migrate_db(db_path=None, db_url=None):
    """Initialize normalized SpendWise schema (SQLite or PostgreSQL) and migrate legacy SQLite records."""
    conn = get_db_connection(db_path=db_path, db_url=db_url)
    try:
        if conn.is_postgres:
            # Fast-path on production boot: skip full schema DDL if already deployed
            reg = conn.execute("SELECT to_regclass('public.users') AS tbl").fetchone()
            if reg and reg['tbl']:
                return
            schema_file = os.path.abspath(
                os.path.join(os.path.dirname(__file__), '..', 'database', 'postgres_schema.sql')
            )
            with open(schema_file, 'r', encoding='utf-8') as f:
                conn.executescript(f.read())
        else:
            has_legacy_tx = (
                _table_exists(conn, 'transactions')
                and 'user_id' not in _column_names(conn, 'transactions')
            )
            has_legacy_budget = (
                _table_exists(conn, 'budget')
                and not _table_exists(conn, 'budgets')
            )

            if has_legacy_tx:
                conn.execute('ALTER TABLE transactions RENAME TO _legacy_transactions')
            if has_legacy_budget:
                conn.execute('ALTER TABLE budget RENAME TO _legacy_budget')

            conn.executescript('''
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    full_name TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    is_active INTEGER NOT NULL DEFAULT 1
                );

                CREATE TABLE IF NOT EXISTS sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    token_id TEXT NOT NULL UNIQUE,
                    device_name TEXT DEFAULT 'Web Browser',
                    ip_address TEXT DEFAULT '',
                    user_agent TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    revoked INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS categories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    name TEXT NOT NULL,
                    type TEXT NOT NULL CHECK(type IN ('expense', 'income', 'both')),
                    icon TEXT DEFAULT 'layers',
                    color TEXT DEFAULT '#8B5CF6',
                    UNIQUE(user_id, name),
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE UNIQUE INDEX IF NOT EXISTS idx_categories_system_name
                ON categories(name)
                WHERE user_id IS NULL;

                CREATE TABLE IF NOT EXISTS transactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    uuid TEXT NOT NULL UNIQUE,
                    description TEXT NOT NULL,
                    amount REAL NOT NULL CHECK(amount > 0),
                    transaction_type TEXT NOT NULL CHECK(transaction_type IN ('income', 'expense')),
                    category TEXT NOT NULL,
                    payment_method TEXT NOT NULL DEFAULT 'UPI',
                    merchant TEXT DEFAULT '',
                    notes TEXT DEFAULT '',
                    transaction_date TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    source TEXT NOT NULL DEFAULT 'Manual' CHECK(source IN ('Manual', 'Notification', 'Import')),
                    reference_id TEXT DEFAULT '',
                    is_deleted INTEGER NOT NULL DEFAULT 0,
                    sync_status TEXT NOT NULL DEFAULT 'synced',
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_tx_user_date ON transactions(user_id, transaction_date DESC);
                CREATE INDEX IF NOT EXISTS idx_tx_user_cat ON transactions(user_id, category);
                CREATE INDEX IF NOT EXISTS idx_tx_user_ref ON transactions(user_id, reference_id);

                CREATE TABLE IF NOT EXISTS budgets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    month TEXT NOT NULL,
                    amount REAL NOT NULL CHECK(amount > 0),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(user_id, month),
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS category_budgets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    month TEXT NOT NULL,
                    category TEXT NOT NULL,
                    amount REAL NOT NULL CHECK(amount > 0),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(user_id, month, category),
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS savings_goals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    target_amount REAL NOT NULL CHECK(target_amount > 0),
                    current_amount REAL NOT NULL DEFAULT 0 CHECK(current_amount >= 0),
                    target_date TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS subscriptions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    amount REAL NOT NULL CHECK(amount > 0),
                    frequency TEXT NOT NULL CHECK(frequency IN ('weekly', 'monthly', 'quarterly', 'yearly')),
                    next_payment_date TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'Bills',
                    is_active INTEGER NOT NULL DEFAULT 1,
                    notes TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS payment_integrations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    app_name TEXT NOT NULL,
                    is_enabled INTEGER NOT NULL DEFAULT 1,
                    income_tracking_enabled INTEGER NOT NULL DEFAULT 0,
                    last_detected_merchant TEXT DEFAULT '',
                    last_detected_amount REAL DEFAULT 0,
                    last_detected_at TEXT DEFAULT '',
                    updated_at TEXT NOT NULL,
                    UNIQUE(user_id, app_name),
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS pending_notifications (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    app_name TEXT NOT NULL,
                    merchant TEXT DEFAULT '',
                    amount REAL NOT NULL CHECK(amount > 0),
                    reference_id TEXT DEFAULT '',
                    transaction_date TEXT NOT NULL,
                    suggested_category TEXT NOT NULL DEFAULT 'Other',
                    transaction_type TEXT NOT NULL DEFAULT 'expense',
                    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'confirmed', 'rejected')),
                    is_duplicate INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS sync_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    device_id TEXT NOT NULL,
                    last_sync_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    records_synced INTEGER NOT NULL DEFAULT 0,
                    details TEXT DEFAULT '',
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS user_settings (
                    user_id INTEGER PRIMARY KEY,
                    currency TEXT NOT NULL DEFAULT 'INR',
                    ai_enabled INTEGER NOT NULL DEFAULT 1,
                    ai_provider TEXT NOT NULL DEFAULT 'local',
                    cloud_sync_enabled INTEGER NOT NULL DEFAULT 1,
                    biometric_lock_enabled INTEGER NOT NULL DEFAULT 0,
                    income_notification_tracking INTEGER NOT NULL DEFAULT 0,
                    monitoring_paused INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );
            ''')

        for name, ctype, icon, color in DEFAULT_CATEGORIES:
            existing = conn.execute(
                "SELECT id FROM categories WHERE user_id IS NULL AND name = ?",
                (name,)
            ).fetchone()
            if not existing:
                conn.execute(
                    "INSERT INTO categories (user_id, name, type, icon, color) VALUES (NULL, ?, ?, ?, ?)",
                    (name, ctype, icon, color)
                )

        conn.commit()
    finally:
        conn.close()


def claim_legacy_data_for_user(conn, user_id):
    """Attach any migrated legacy SQLite transactions/budgets to the first registered user."""
    if conn.is_postgres:
        return {'transactions': 0, 'budgets': 0}

    now = datetime.now(timezone.utc).isoformat()
    claimed_tx = 0
    claimed_budgets = 0

    if _table_exists(conn, '_legacy_transactions'):
        rows = conn.execute('SELECT * FROM _legacy_transactions').fetchall()
        for row in rows:
            cat_raw = (row['category'] or 'Expense').strip()
            tx_type = 'income' if cat_raw.lower() == 'income' else 'expense'
            mapped_cat = 'Salary' if tx_type == 'income' else 'Other'
            tx_date = row['date'] or now[:10]
            conn.execute(
                '''INSERT INTO transactions
                   (user_id, uuid, description, amount, transaction_type, category,
                    payment_method, merchant, notes, transaction_date, created_at, updated_at, source)
                   VALUES (?, ?, ?, ?, ?, ?, 'Cash', '', 'Migrated from Smart Expense Tracker', ?, ?, ?, 'Import')''',
                (user_id, str(uuid.uuid4()), row['name'], float(row['amount']),
                 tx_type, mapped_cat, tx_date, now, now)
            )
            claimed_tx += 1
        conn.execute('DROP TABLE _legacy_transactions')

    if _table_exists(conn, '_legacy_budget'):
        rows = conn.execute('SELECT * FROM _legacy_budget').fetchall()
        for row in rows:
            conn.execute(
                '''INSERT INTO budgets (user_id, month, amount, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT (user_id, month) DO NOTHING''',
                (user_id, row['month'], float(row['amount']), now, now)
            )
            claimed_budgets += 1
        conn.execute('DROP TABLE _legacy_budget')

    return {'transactions': claimed_tx, 'budgets': claimed_budgets}


def has_unclaimed_legacy_data(conn):
    """Check if legacy SQLite tables still hold unclaimed records."""
    if conn.is_postgres:
        return False
    tx_count = 0
    if _table_exists(conn, '_legacy_transactions'):
        tx_count = conn.execute('SELECT COUNT(*) FROM _legacy_transactions').fetchone()[0]
    return tx_count > 0
