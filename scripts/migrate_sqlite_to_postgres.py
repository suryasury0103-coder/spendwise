"""
Idempotent SQLite -> Supabase PostgreSQL Migration Script.

Usage:
    python scripts/migrate_sqlite_to_postgres.py --sqlite database.db

Requires DATABASE_URL environment variable (PostgreSQL connection string).
Creates a backup of the SQLite database before migrating and never deletes the original.
"""

import os
import sys
import shutil
import sqlite3
import argparse
from datetime import datetime, timezone
from dotenv import load_dotenv

load_dotenv()

TABLES_IN_ORDER = [
    ('users', 'id', ['id', 'username', 'email', 'password_hash', 'full_name', 'created_at', 'is_active']),
    ('sessions', 'id', ['id', 'user_id', 'token_id', 'device_name', 'ip_address', 'user_agent', 'created_at', 'expires_at', 'revoked']),
    ('categories', 'id', ['id', 'user_id', 'name', 'type', 'icon', 'color']),
    ('transactions', 'id', ['id', 'user_id', 'uuid', 'description', 'amount', 'transaction_type', 'category', 'payment_method', 'merchant', 'notes', 'transaction_date', 'created_at', 'updated_at', 'source', 'reference_id', 'is_deleted', 'sync_status']),
    ('budgets', 'id', ['id', 'user_id', 'month', 'amount', 'created_at', 'updated_at']),
    ('category_budgets', 'id', ['id', 'user_id', 'month', 'category', 'amount', 'created_at', 'updated_at']),
    ('savings_goals', 'id', ['id', 'user_id', 'name', 'target_amount', 'current_amount', 'target_date', 'created_at', 'updated_at']),
    ('subscriptions', 'id', ['id', 'user_id', 'name', 'amount', 'frequency', 'next_payment_date', 'category', 'is_active', 'notes', 'created_at', 'updated_at']),
    ('payment_integrations', 'id', ['id', 'user_id', 'app_name', 'is_enabled', 'income_tracking_enabled', 'last_detected_merchant', 'last_detected_amount', 'last_detected_at', 'updated_at']),
    ('pending_notifications', 'id', ['id', 'user_id', 'app_name', 'merchant', 'amount', 'reference_id', 'transaction_date', 'suggested_category', 'transaction_type', 'status', 'is_duplicate', 'created_at']),
    ('sync_records', 'id', ['id', 'user_id', 'device_id', 'last_sync_at', 'status', 'records_synced', 'details']),
    ('user_settings', None, ['user_id', 'currency', 'ai_enabled', 'ai_provider', 'cloud_sync_enabled', 'biometric_lock_enabled', 'income_notification_tracking', 'monitoring_paused', 'updated_at']),
]


def backup_sqlite(sqlite_path: str) -> str:
    os.makedirs('backups', exist_ok=True)
    ts = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')
    backup_path = os.path.join('backups', f'database_backup_{ts}.db')
    shutil.copy2(sqlite_path, backup_path)
    return backup_path


def migrate(sqlite_path: str, pg_url: str, schema_path: str = 'database/postgres_schema.sql'):
    import psycopg

    if not os.path.exists(sqlite_path):
        raise FileNotFoundError(f"SQLite database not found: {sqlite_path}")

    backup_path = backup_sqlite(sqlite_path)
    print(f"[1/4] Backup created: {backup_path}")

    sq_conn = sqlite3.connect(sqlite_path)
    sq_conn.row_factory = sqlite3.Row

    # Ensure SSL for Supabase / hosted PostgreSQL unless explicitly disabled
    conninfo = pg_url
    if 'sslmode=' not in conninfo and 'localhost' not in conninfo and '127.0.0.1' not in conninfo:
        sep = '&' if '?' in conninfo else '?'
        conninfo = f"{conninfo}{sep}sslmode=require"

    with psycopg.connect(conninfo) as pg_conn:
        with open(schema_path, 'r', encoding='utf-8') as f:
            schema_sql = f.read()
        with pg_conn.cursor() as cur:
            cur.execute(schema_sql)
        pg_conn.commit()
        print("[2/4] PostgreSQL schema verified/created.")

        with pg_conn.cursor() as cur:
            for table, pk_col, cols in TABLES_IN_ORDER:
                rows = sq_conn.execute(f"SELECT {', '.join(cols)} FROM {table}").fetchall()
                if not rows:
                    continue
                placeholders = ', '.join(['%s'] * len(cols))
                col_list = ', '.join(cols)
                sql = f"INSERT INTO {table} ({col_list}) VALUES ({placeholders}) ON CONFLICT DO NOTHING"
                for row in rows:
                    cur.execute(sql, tuple(row[c] for c in cols))

                if pk_col:
                    cur.execute(
                        f"SELECT setval(pg_get_serial_sequence('{table}', '{pk_col}'), COALESCE((SELECT MAX({pk_col}) FROM {table}), 1), true)"
                    )
        pg_conn.commit()
        print("[3/4] All tables migrated and sequences synchronized.")

        # Verification: counts and financial totals
        mismatches = []
        with pg_conn.cursor() as cur:
            for table, _, _ in TABLES_IN_ORDER:
                sq_cnt = sq_conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                cur.execute(f"SELECT COUNT(*) FROM {table}")
                pg_cnt = cur.fetchone()[0]
                if pg_cnt < sq_cnt:
                    mismatches.append((table, sq_cnt, pg_cnt))

            sq_tot = sq_conn.execute(
                "SELECT COALESCE(SUM(CASE WHEN transaction_type='income' THEN amount ELSE 0 END),0), "
                "COALESCE(SUM(CASE WHEN transaction_type='expense' THEN amount ELSE 0 END),0) "
                "FROM transactions WHERE is_deleted=0"
            ).fetchone()
            cur.execute(
                "SELECT COALESCE(SUM(CASE WHEN transaction_type='income' THEN amount ELSE 0 END),0), "
                "COALESCE(SUM(CASE WHEN transaction_type='expense' THEN amount ELSE 0 END),0) "
                "FROM transactions WHERE is_deleted=0"
            )
            pg_tot = cur.fetchone()

        print(f"[4/4] Verification — SQLite totals (inc/exp): {sq_tot} | PostgreSQL totals: ({float(pg_tot[0])}, {float(pg_tot[1])})")
        if mismatches:
            raise RuntimeError(f"Row count mismatch detected: {mismatches}")

    sq_conn.close()
    print("Migration completed and verified successfully.")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Migrate SpendWise SQLite DB to PostgreSQL.')
    parser.add_argument('--sqlite', default=os.environ.get('DATABASE_PATH', 'database.db'))
    parser.add_argument('--schema', default='database/postgres_schema.sql')
    args = parser.parse_args()

    db_url = os.environ.get('DATABASE_URL', '').strip()
    if not db_url:
        print("ERROR: DATABASE_URL environment variable is not set.", file=sys.stderr)
        sys.exit(1)

    migrate(args.sqlite, db_url, args.schema)
