import os
import sqlite3
import uuid
import pytest

# Force isolated SQLite during pytest collection & execution
os.environ['DATABASE_URL'] = ''

from app import create_app


@pytest.fixture
def client(tmp_path):
    db_file = tmp_path / "test_spendwise.db"
    app = create_app({'TESTING': True, 'DATABASE_PATH': str(db_file), 'DATABASE_URL': ''})
    with app.test_client() as c:
        yield c


def register_and_headers(client, username="alice", email="alice@example.com", password="Password123"):
    res = client.post('/api/auth/register', json={
        'username': username,
        'email': email,
        'password': password,
        'full_name': username.title(),
    })
    assert res.status_code == 201
    data = res.get_json()
    return {'Authorization': f"Bearer {data['token']}"}, data['user']


def test_legacy_migration_preserves_records(tmp_path):
    db_file = tmp_path / "legacy.db"
    conn = sqlite3.connect(db_file)
    conn.execute("CREATE TABLE transactions (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, amount REAL, category TEXT, date TEXT)")
    conn.execute("INSERT INTO transactions (name, amount, category, date) VALUES ('Salary', 50000, 'Income', '2026-12-01')")
    conn.execute("INSERT INTO transactions (name, amount, category, date) VALUES ('Coffee', 150, 'Expense', '2026-12-02')")
    conn.execute("CREATE TABLE budget (id INTEGER PRIMARY KEY, amount REAL, month TEXT UNIQUE)")
    conn.execute("INSERT INTO budget (amount, month) VALUES (20000, '2026-12')")
    conn.commit()
    conn.close()

    app = create_app({'TESTING': True, 'DATABASE_PATH': str(db_file), 'DATABASE_URL': ''})
    with app.test_client() as c:
        headers, _ = register_and_headers(c)
        tx_res = c.get('/api/transactions', headers=headers)
        assert tx_res.status_code == 200
        txs = tx_res.get_json()['transactions']
        assert len(txs) == 2
        assert {t['description'] for t in txs} == {'Salary', 'Coffee'}


def test_auth_and_user_isolation(client):
    h_alice, _ = register_and_headers(client, "alice", "alice@test.com", "Pass1234")
    h_bob, _ = register_and_headers(client, "bob", "bob@test.com", "Pass1234")

    # Alice creates a transaction
    r = client.post('/api/transactions', headers=h_alice, json={
        'description': 'Swiggy Dinner',
        'merchant': 'Swiggy',
        'amount': 450,
        'transaction_type': 'expense',
        'category': 'Auto',
    })
    assert r.status_code == 201
    tx = r.get_json()['transaction']
    assert tx['category'] == 'Food'

    # Bob cannot see, edit, or delete Alice's transaction
    bob_list = client.get('/api/transactions', headers=h_bob).get_json()['transactions']
    assert len(bob_list) == 0
    assert client.put(f"/api/transactions/{tx['id']}", headers=h_bob, json={'amount': 1}).status_code == 404
    assert client.delete(f"/api/transactions/{tx['id']}", headers=h_bob).status_code == 404


def test_budgets_prediction_goals_subs_and_analytics(client):
    headers, _ = register_and_headers(client)
    client.post('/api/transactions', headers=headers, json={
        'description': 'Monthly Salary', 'amount': 60000, 'transaction_type': 'income', 'category': 'Salary'
    })
    client.post('/api/transactions', headers=headers, json={
        'description': 'Swiggy Lunch', 'merchant': 'Swiggy', 'amount': 1200, 'transaction_type': 'expense', 'category': 'Food'
    })
    assert client.post('/api/budgets', headers=headers, json={'amount': 15000}).status_code == 200
    assert client.post('/api/budgets/categories', headers=headers, json={'category': 'Food', 'amount': 5000}).status_code == 200

    b = client.get('/api/budgets', headers=headers).get_json()
    assert b['monthly_budget'] == 15000
    assert b['prediction']['projected_monthly_spend'] > 0

    g = client.post('/api/goals', headers=headers, json={
        'name': 'Laptop', 'target_amount': 60000, 'current_amount': 15000, 'target_date': '2027-06-01'
    })
    assert g.status_code == 201
    assert g.get_json()['goal']['progress_percentage'] == 25.0

    s = client.post('/api/subscriptions', headers=headers, json={
        'name': 'Netflix', 'amount': 649, 'frequency': 'monthly', 'next_payment_date': '2026-12-30'
    })
    assert s.status_code == 201

    dash = client.get('/api/dashboard', headers=headers).get_json()
    assert 0 <= dash['health_score']['score'] <= 100

    pdf = client.get('/api/analytics/export/pdf', headers=headers)
    assert pdf.status_code == 200
    assert pdf.data.startswith(b'%PDF')


def test_ai_assistant_uses_exact_facts(client):
    headers, _ = register_and_headers(client)
    client.post('/api/transactions', headers=headers, json={
        'description': 'Zomato Order', 'merchant': 'Zomato', 'amount': 800, 'transaction_type': 'expense', 'category': 'Food'
    })
    res = client.post('/api/ai/ask', headers=headers, json={'question': 'How much did I spend on food this month?'})
    assert res.status_code == 200
    data = res.get_json()
    assert data['facts']['category_spend'] == 800.0
    assert '800.00' in data['answer']


def test_mobile_review_duplicate_and_offline_sync(client):
    headers, _ = register_and_headers(client)
    r1 = client.post('/api/mobile/transactions/review', headers=headers, json={
        'app_name': 'Google Pay', 'merchant': 'Uber', 'amount': 320, 'reference_id': 'UTR1001'
    })
    assert r1.status_code == 201
    pid = r1.get_json()['review_item']['id']

    # Confirm review
    c1 = client.post('/api/mobile/transactions/confirm', headers=headers, json={'pending_id': pid})
    assert c1.status_code == 201

    # Duplicate check
    r2 = client.post('/api/mobile/transactions/review', headers=headers, json={
        'app_name': 'Google Pay', 'merchant': 'Uber', 'amount': 320, 'reference_id': 'UTR1001'
    })
    assert r2.get_json()['review_item']['is_duplicate'] == 1

    # Offline sync batch
    sync_res = client.post('/api/sync', headers=headers, json={
        'device_id': 'pixel-8',
        'transactions': [{
            'uuid': str(uuid.uuid4()),
            'description': 'Offline Metro',
            'amount': 60,
            'transaction_type': 'expense',
            'category': 'Transport',
            'transaction_date': '2026-12-27',
            'source': 'Notification'
        }]
    })
    assert sync_res.status_code == 200
    assert sync_res.get_json()['applied'] == 1


def test_health_endpoint_and_postgres_helpers(client, tmp_path):
    res = client.get('/api/health')
    assert res.status_code == 200
    data = res.get_json()
    assert data['status'] == 'ok'
    assert data['database'] == 'connected'
    assert data['backend'] == 'sqlite'

    from backend.db import _translate_qmark_to_percent, _ensure_ssl_url
    assert _translate_qmark_to_percent("SELECT * FROM t WHERE a = ? AND b = '?'") == "SELECT * FROM t WHERE a = %s AND b = '?'"
    assert "sslmode=require" in _ensure_ssl_url("postgres://user:pass@db.supabase.co:5432/postgres")


def test_security_sessions_rate_limit_and_privacy(client):
    headers, _ = register_and_headers(client, "secuser", "sec@test.com", "StrongPass1")

    # Active sessions & change password
    sess = client.get('/api/auth/sessions', headers=headers)
    assert sess.status_code == 200
    assert len(sess.get_json()['sessions']) == 1

    cp = client.post('/api/auth/change-password', headers=headers, json={
        'current_password': 'StrongPass1',
        'new_password': 'NewStrongPass2'
    })
    assert cp.status_code == 200

    # Encrypted backup & privacy export
    enc = client.get('/api/sync/backup', headers=headers)
    assert enc.status_code == 200
    assert len(enc.data) > 20

    exp = client.get('/api/privacy/export', headers=headers)
    assert exp.status_code == 200
    assert exp.get_json()['user']['username'] == 'secuser'

    # Delete account
    del_acc = client.post('/api/privacy/delete-account', headers=headers)
    assert del_acc.status_code == 200
    assert client.get('/api/transactions', headers=headers).status_code == 401


def test_missing_user_context_rejected_and_cross_user_isolation(client):
    # Unauthenticated requests must be rejected
    for ep in ('/api/transactions', '/api/budgets', '/api/goals', '/api/subscriptions', '/api/auth/me'):
        assert client.get(ep).status_code == 401

    h_a, _ = register_and_headers(client, "usera", "usera@test.com", "Pass1234")
    h_b, _ = register_and_headers(client, "userb", "userb@test.com", "Pass1234")

    g_res = client.post('/api/goals', headers=h_a, json={
        'name': 'Secret Goal', 'target_amount': 10000, 'target_date': '2027-01-01'
    })
    assert g_res.status_code == 201
    gid = g_res.get_json()['goal']['id']

    assert len(client.get('/api/goals', headers=h_b).get_json()['goals']) == 0
    assert client.put(f'/api/goals/{gid}', headers=h_b, json={'name': 'Hijack'}).status_code == 404
    assert client.delete(f'/api/goals/{gid}', headers=h_b).status_code == 404


def test_system_categories_unique_and_user_categories_preserved(tmp_path):
    from backend.db import get_db_connection
    from backend.migrations import init_and_migrate_db

    db_file = str(tmp_path / "cat_test.db")
    init_and_migrate_db(db_path=db_file)
    conn = get_db_connection(db_path=db_file)
    try:
        # Duplicate system category (user_id IS NULL) must fail
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO categories (user_id, name, type, icon, color) VALUES (NULL, 'Food', 'expense', 'x', '#000')"
            )

        # User-defined categories for different users must succeed even with same name
        u1 = conn.insert_returning_id(
            "INSERT INTO users (username, email, password_hash, created_at) VALUES ('u1', 'u1@t.com', 'h', '2027-01-01')"
        )
        u2 = conn.insert_returning_id(
            "INSERT INTO users (username, email, password_hash, created_at) VALUES ('u2', 'u2@t.com', 'h', '2027-01-01')"
        )
        conn.execute(
            "INSERT INTO categories (user_id, name, type, icon, color) VALUES (?, 'Pets', 'expense', 'paw', '#fff')",
            (u1,)
        )
        conn.execute(
            "INSERT INTO categories (user_id, name, type, icon, color) VALUES (?, 'Pets', 'expense', 'paw', '#fff')",
            (u2,)
        )
        conn.commit()
        cnt = conn.execute("SELECT COUNT(*) AS c FROM categories WHERE name = 'Pets'").fetchone()['c']
        assert cnt == 2
    finally:
        conn.close()


def test_rls_context_isolation_and_pool_rollback_cleanup():
    from backend.db import DBConnection, _is_transaction_pooler

    # Verify transaction pooler detection only triggers for pooler URLs
    assert _is_transaction_pooler("postgresql://u:p@aws-0-ap-south-1.pooler.supabase.com:6543/postgres") is True
    assert _is_transaction_pooler("postgresql://u:p@db.xyz.supabase.co:5432/postgres") is False

    class FakeRawConn:
        def __init__(self):
            self.calls = []
            self.rollbacks = 0
            self.commits = 0

        def execute(self, sql, params=()):
            self.calls.append((sql, params))
            return self

        def commit(self):
            self.commits += 1

        def rollback(self):
            self.rollbacks += 1

    class FakePool:
        def __init__(self):
            self.conn = FakeRawConn()
            self.returned = []

        def getconn(self):
            return self.conn

        def putconn(self, c):
            self.returned.append(c)

    pool = FakePool()
    db1 = DBConnection(pool.getconn(), is_postgres=True, pool=pool)
    db1.set_rls_user(42)
    db1.execute("SELECT * FROM transactions WHERE user_id = ?", (42,))
    # Simulate failed/uncommitted transaction closed and returned to pool
    db1.close()

    assert pool.conn.rollbacks == 1
    assert len(pool.returned) == 1
    assert db1._rls_user_id is None
    assert any("set_config('app.current_user_id', %s, true)" in sql and params == ('42',) for sql, params in pool.conn.calls)

    # Reuse same pooled connection for a different user: must apply new user_id
    pool.conn.calls.clear()
    db2 = DBConnection(pool.getconn(), is_postgres=True, pool=pool)
    db2.set_rls_user(99)
    db2.execute("SELECT * FROM transactions WHERE user_id = ?", (99,))
    assert pool.conn.calls[0] == ("SELECT set_config('app.current_user_id', %s, true)", ('99',))
    db2.commit()
    db2.close()
    assert pool.conn.commits == 1
    assert pool.conn.rollbacks == 2
