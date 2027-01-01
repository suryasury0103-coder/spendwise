import os
import re
import atexit
import sqlite3
from flask import current_app, g

_pg_pools = {}


def _translate_qmark_to_percent(sql: str) -> str:
    """Replace ? placeholders with %s outside of single-quoted SQL string literals."""
    parts = re.split(r"('(?:''|[^'])*')", sql)
    for i in range(0, len(parts), 2):
        parts[i] = parts[i].replace('?', '%s')
    return ''.join(parts)


def _ensure_ssl_url(db_url: str) -> str:
    if db_url.startswith('postgres://'):
        db_url = 'postgresql://' + db_url[len('postgres://'):]
    if 'sslmode=' not in db_url and 'localhost' not in db_url and '127.0.0.1' not in db_url:
        sep = '&' if '?' in db_url else '?'
        db_url = f"{db_url}{sep}sslmode=require"
    return db_url


def _is_transaction_pooler(db_url: str) -> bool:
    """Detect Supabase PgBouncer/Supavisor transaction pooling (port 6543 or explicit flag)."""
    if os.environ.get('DB_TRANSACTION_POOLER', '') == '1':
        return True
    return ':6543' in db_url or 'pooler.supabase.com' in db_url


def _get_pg_pool(db_url: str):
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool

    norm_url = _ensure_ssl_url(db_url)
    # Prefer Supabase Transaction Pooler (6543) over Session Pooler (5432) to avoid max_clients limits
    if 'pooler.supabase.com:5432' in norm_url and os.environ.get('DB_FORCE_SESSION_POOLER', '') != '1':
        norm_url = norm_url.replace('pooler.supabase.com:5432', 'pooler.supabase.com:6543')

    if norm_url not in _pg_pools:
        conn_kwargs = {'row_factory': dict_row}
        if _is_transaction_pooler(norm_url):
            # Disable server-side prepared statements for PgBouncer transaction pooling
            conn_kwargs['prepare_threshold'] = None
        _pg_pools[norm_url] = ConnectionPool(
            conninfo=norm_url,
            min_size=0,
            max_size=5,
            max_idle=120,
            check=ConnectionPool.check_connection,
            kwargs=conn_kwargs,
            open=True,
        )
    return _pg_pools[norm_url]


def close_all_pools():
    for pool in list(_pg_pools.values()):
        try:
            pool.close()
        except Exception:
            pass
    _pg_pools.clear()


atexit.register(close_all_pools)


class DBConnection:
    """Unified database adapter supporting SQLite and PostgreSQL (Supabase) with RLS context."""

    def __init__(self, raw_conn, is_postgres: bool = False, pool=None):
        self._conn = raw_conn
        self.is_postgres = is_postgres
        self._pool = pool
        self._rls_user_id = None
        self._rls_applied_in_tx = False

    def set_rls_user(self, user_id):
        """Set verified backend user ID for transaction-local PostgreSQL RLS."""
        uid_int = int(user_id) if user_id is not None else None
        if uid_int != self._rls_user_id:
            self._rls_user_id = uid_int
            self._rls_applied_in_tx = False
        if self.is_postgres and self._rls_user_id is not None and not self._rls_applied_in_tx:
            self._apply_rls_context()

    def _apply_rls_context(self):
        if self.is_postgres and self._rls_user_id is not None and not self._rls_applied_in_tx:
            # Transaction-local (is_local=true) so context resets on COMMIT/ROLLBACK
            self._conn.execute(
                "SELECT set_config('app.current_user_id', %s, true)",
                (str(self._rls_user_id),)
            )
            self._rls_applied_in_tx = True

    def execute(self, sql: str, params=()):
        if self.is_postgres:
            self._apply_rls_context()
            pg_sql = _translate_qmark_to_percent(sql)
            return self._conn.execute(pg_sql, params or ())
        return self._conn.execute(sql, params or ())

    def insert_returning_id(self, sql: str, params=()) -> int:
        if self.is_postgres:
            self._apply_rls_context()
            pg_sql = _translate_qmark_to_percent(sql).rstrip().rstrip(';')
            if 'returning' not in pg_sql.lower():
                pg_sql = f"{pg_sql} RETURNING id"
            row = self._conn.execute(pg_sql, params or ()).fetchone()
            return int(row['id'])
        cur = self._conn.execute(sql, params or ())
        return int(cur.lastrowid)

    def executescript(self, sql: str):
        if self.is_postgres:
            self._apply_rls_context()
            with self._conn.cursor() as cur:
                cur.execute(sql)
        else:
            self._conn.executescript(sql)

    def commit(self):
        self._conn.commit()
        self._rls_applied_in_tx = False

    def rollback(self):
        self._conn.rollback()
        self._rls_applied_in_tx = False

    def close(self):
        if self.is_postgres:
            try:
                # Ensure any failed or uncommitted transaction is rolled back
                self._conn.rollback()
            except Exception:
                pass
            self._rls_user_id = None
            self._rls_applied_in_tx = False
            if self._pool is not None:
                self._pool.putconn(self._conn)
            else:
                self._conn.close()
        else:
            self._conn.close()


def is_postgres_configured() -> bool:
    try:
        url = current_app.config.get('DATABASE_URL', '')
    except RuntimeError:
        url = ''
    return bool(url and (url.startswith('postgres://') or url.startswith('postgresql://')))


def get_db_connection(db_path=None, db_url=None) -> DBConnection:
    """Create or acquire a configured SQLite or PostgreSQL connection."""
    if db_url is None:
        try:
            db_url = current_app.config.get('DATABASE_URL', '')
        except RuntimeError:
            db_url = ''

    if db_url and (db_url.startswith('postgres://') or db_url.startswith('postgresql://')):
        norm_url = _ensure_ssl_url(db_url)
        if 'pooler.supabase.com:5432' in norm_url and os.environ.get('DB_FORCE_SESSION_POOLER', '') != '1':
            norm_url = norm_url.replace('pooler.supabase.com:5432', 'pooler.supabase.com:6543')

        if _is_transaction_pooler(norm_url):
            # Supavisor (:6543) is already a server-side transaction pooler;
            # connect directly with short timeout to avoid client-side PoolTimeout deadlocks.
            import psycopg
            from psycopg.rows import dict_row
            raw = psycopg.connect(
                norm_url,
                connect_timeout=8,
                row_factory=dict_row,
                prepare_threshold=None,
            )
            return DBConnection(raw, is_postgres=True, pool=None)

        pool = _get_pg_pool(norm_url)
        raw = pool.getconn()
        return DBConnection(raw, is_postgres=True, pool=pool)

    path = db_path or current_app.config['DATABASE_PATH']
    conn = sqlite3.connect(path, detect_types=sqlite3.PARSE_DECLTYPES)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    conn.execute('PRAGMA journal_mode = WAL')
    return DBConnection(conn, is_postgres=False)


def get_db() -> DBConnection:
    """Get request-scoped database connection, bound to verified user context if authenticated."""
    if 'db' not in g:
        g.db = get_db_connection()
    uid = getattr(g, 'authenticated_user_id', None)
    if uid is not None:
        g.db.set_rls_user(uid)
    return g.db


def close_db(e=None):
    """Close/return request-scoped database connection."""
    db = g.pop('db', None)
    if db is not None:
        db.close()
