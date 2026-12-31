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


def _get_pg_pool(db_url: str):
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool

    norm_url = _ensure_ssl_url(db_url)
    if norm_url not in _pg_pools:
        _pg_pools[norm_url] = ConnectionPool(
            conninfo=norm_url,
            min_size=1,
            max_size=10,
            kwargs={'row_factory': dict_row},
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
    """Unified database adapter supporting SQLite and PostgreSQL (Supabase)."""

    def __init__(self, raw_conn, is_postgres: bool = False, pool=None):
        self._conn = raw_conn
        self.is_postgres = is_postgres
        self._pool = pool

    def execute(self, sql: str, params=()):
        if self.is_postgres:
            pg_sql = _translate_qmark_to_percent(sql)
            return self._conn.execute(pg_sql, params or ())
        return self._conn.execute(sql, params or ())

    def insert_returning_id(self, sql: str, params=()) -> int:
        if self.is_postgres:
            pg_sql = _translate_qmark_to_percent(sql).rstrip().rstrip(';')
            if 'returning' not in pg_sql.lower():
                pg_sql = f"{pg_sql} RETURNING id"
            row = self._conn.execute(pg_sql, params or ()).fetchone()
            return int(row['id'])
        cur = self._conn.execute(sql, params or ())
        return int(cur.lastrowid)

    def executescript(self, sql: str):
        if self.is_postgres:
            with self._conn.cursor() as cur:
                cur.execute(sql)
        else:
            self._conn.executescript(sql)

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        if self.is_postgres and self._pool is not None:
            self._pool.putconn(self._conn)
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
        pool = _get_pg_pool(db_url)
        raw = pool.getconn()
        return DBConnection(raw, is_postgres=True, pool=pool)

    path = db_path or current_app.config['DATABASE_PATH']
    conn = sqlite3.connect(path, detect_types=sqlite3.PARSE_DECLTYPES)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    conn.execute('PRAGMA journal_mode = WAL')
    return DBConnection(conn, is_postgres=False)


def get_db() -> DBConnection:
    """Get request-scoped database connection."""
    if 'db' not in g:
        g.db = get_db_connection()
    return g.db


def close_db(e=None):
    """Close/return request-scoped database connection."""
    db = g.pop('db', None)
    if db is not None:
        db.close()
