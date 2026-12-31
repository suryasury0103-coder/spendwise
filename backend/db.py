import sqlite3
from flask import current_app, g


def get_db_connection(db_path=None):
    """Create a configured SQLite connection with foreign keys and WAL mode."""
    path = db_path or current_app.config['DATABASE_PATH']
    conn = sqlite3.connect(path, detect_types=sqlite3.PARSE_DECLTYPES)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    conn.execute('PRAGMA journal_mode = WAL')
    return conn


def get_db():
    """Get request-scoped SQLite connection."""
    if 'db' not in g:
        g.db = get_db_connection()
    return g.db


def close_db(e=None):
    """Close request-scoped SQLite connection."""
    db = g.pop('db', None)
    if db is not None:
        db.close()
