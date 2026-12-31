(() => {
    const state = {
        csrfToken: document.querySelector('meta[name="csrf-token"]')?.content || '',
        charts: {},
        currentSection: 'dashboard',
        currencySymbol: '₹',
    };

    const TITLES = {
        dashboard: 'Dashboard',
        transactions: 'Transactions',
        budgets: 'Budgets',
        analytics: 'Analytics & Reports',
        goals: 'Savings Goals',
        subscriptions: 'Subscriptions',
        ai: 'AI Financial Assistant',
        integrations: 'Payment Integration',
        security: 'Security & Privacy',
        settings: 'Settings',
    };

    function fmt(num) {
        const n = Number(num || 0);
        return `${state.currencySymbol}${n.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
    }

    function toast(msg, isError = false) {
        const container = document.getElementById('toast-container');
        const el = document.createElement('div');
        el.className = 'toast';
        if (isError) el.style.borderColor = 'var(--rose)';
        el.textContent = msg;
        container.appendChild(el);
        setTimeout(() => el.remove(), 3500);
    }

    async function api(url, options = {}) {
        const opts = { ...options };
        opts.headers = {
            'Content-Type': 'application/json',
            'X-CSRF-Token': state.csrfToken,
            ...(options.headers || {}),
        };
        const res = await fetch(url, opts);
        if (res.status === 401) {
            showAuthScreen();
            throw new Error('Authentication required');
        }
        const contentType = res.headers.get('content-type') || '';
        const data = contentType.includes('application/json') ? await res.json() : await res.text();
        if (!res.ok) {
            throw new Error(data.error || 'Request failed');
        }
        return data;
    }

    function showAuthScreen() {
        document.getElementById('auth-screen').classList.remove('hidden');
        document.getElementById('app-shell').classList.add('hidden');
    }

    function showAppShell(user) {
        document.getElementById('auth-screen').classList.add('hidden');
        document.getElementById('app-shell').classList.remove('hidden');
        if (user) {
            document.getElementById('user-display-name').textContent = user.full_name || user.username;
            document.getElementById('user-display-email').textContent = user.email;
            document.getElementById('user-avatar').textContent = (user.username || 'U')[0].toUpperCase();
        }
        loadSection('dashboard');
    }

    // ---- AUTH HANDLERS ----
    document.querySelectorAll('.auth-tab').forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('.auth-tab').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            const tab = btn.dataset.authTab;
            document.getElementById('login-form').classList.toggle('hidden', tab !== 'login');
            document.getElementById('register-form').classList.toggle('hidden', tab !== 'register');
            document.getElementById('auth-error').classList.add('hidden');
        });
    });

    document.getElementById('login-form').addEventListener('submit', async (e) => {
        e.preventDefault();
        const errBox = document.getElementById('auth-error');
        errBox.classList.add('hidden');
        try {
            const data = await api('/api/auth/login', {
                method: 'POST',
                body: JSON.stringify({
                    username: document.getElementById('login-identifier').value,
                    password: document.getElementById('login-password').value,
                })
            });
            state.csrfToken = data.csrf_token;
            showAppShell(data.user);
        } catch (err) {
            errBox.textContent = err.message;
            errBox.classList.remove('hidden');
        }
    });

    document.getElementById('register-form').addEventListener('submit', async (e) => {
        e.preventDefault();
        const errBox = document.getElementById('auth-error');
        errBox.classList.add('hidden');
        try {
            const data = await api('/api/auth/register', {
                method: 'POST',
                body: JSON.stringify({
                    full_name: document.getElementById('reg-fullname').value,
                    username: document.getElementById('reg-username').value,
                    email: document.getElementById('reg-email').value,
                    password: document.getElementById('reg-password').value,
                })
            });
            state.csrfToken = data.csrf_token;
            if (data.claimed_legacy?.transactions > 0) {
                toast(`Migrated ${data.claimed_legacy.transactions} existing transaction(s)!`);
            }
            showAppShell(data.user);
        } catch (err) {
            errBox.textContent = err.message;
            errBox.classList.remove('hidden');
        }
    });

    document.getElementById('logout-btn').addEventListener('click', async () => {
        try { await api('/api/auth/logout', { method: 'POST' }); } catch (_) {}
        showAuthScreen();
    });

    // ---- NAVIGATION ----
    function loadSection(section) {
        state.currentSection = section;
        document.getElementById('page-title').textContent = TITLES[section] || 'SpendWise';
        document.querySelectorAll('.nav-item').forEach(a => {
            a.classList.toggle('active', a.dataset.section === section);
        });
        document.querySelectorAll('.view-section').forEach(s => {
            s.classList.toggle('hidden', s.id !== `section-${section}`);
        });
        document.getElementById('sidebar').classList.remove('open');

        if (section === 'dashboard') loadDashboard();
        else if (section === 'transactions') loadTransactions();
        else if (section === 'budgets') loadBudgets();
        else if (section === 'analytics') loadAnalytics();
        else if (section === 'goals') loadGoals();
        else if (section === 'subscriptions') loadSubscriptions();
        else if (section === 'integrations') loadIntegrations();
        else if (section === 'security') loadSecurity();
        else if (section === 'settings') loadSettings();
    }

    document.querySelectorAll('.nav-item').forEach(a => {
        a.addEventListener('click', (e) => {
            e.preventDefault();
            loadSection(a.dataset.section);
        });
    });

    document.querySelectorAll('[data-nav-jump]').forEach(a => {
        a.addEventListener('click', (e) => {
            e.preventDefault();
            loadSection(a.dataset.navJump);
        });
    });

    document.getElementById('open-sidebar-btn').addEventListener('click', () => {
        document.getElementById('sidebar').classList.add('open');
    });
    document.getElementById('close-sidebar-btn').addEventListener('click', () => {
        document.getElementById('sidebar').classList.remove('open');
    });

    // ---- CHART HELPER ----
    function renderChart(id, config) {
        if (state.charts[id]) state.charts[id].destroy();
        const ctx = document.getElementById(id)?.getContext('2d');
        if (!ctx) return;
        state.charts[id] = new Chart(ctx, config);
    }

    // ---- 1. DASHBOARD ----
    async function loadDashboard() {
        try {
            const d = await api('/api/dashboard');
            document.getElementById('kpi-total-income').textContent = fmt(d.total_income);
            document.getElementById('kpi-total-expenses').textContent = fmt(d.total_expenses);
            document.getElementById('kpi-balance').textContent = fmt(d.balance);
            document.getElementById('kpi-monthly-savings').textContent = fmt(d.monthly_savings);
            document.getElementById('kpi-savings-pct').textContent = `${d.savings_percentage}% of monthly income`;
            document.getElementById('kpi-budget-usage').textContent = `${d.budget_percentage}%`;
            document.getElementById('kpi-budget-bar').style.width = `${d.budget_percentage}%`;
            document.getElementById('kpi-budget-sub').textContent = d.budget_amount > 0
                ? `${fmt(d.monthly_expenses)} of ${fmt(d.budget_amount)}`
                : 'No monthly budget set';

            const alertEl = document.getElementById('dash-budget-alert');
            if (d.budget_alert) {
                alertEl.textContent = d.budget_alert.message;
                alertEl.className = `alert ${d.budget_alert.level === 'critical' ? 'alert-danger' : d.budget_alert.level === 'warning' ? 'alert-warning' : 'alert-info'}`;
            } else {
                alertEl.className = 'alert hidden';
            }

            document.getElementById('kpi-health-score').textContent = d.health_score.score;
            const bd = d.health_score.breakdown;
            document.getElementById('kpi-health-breakdown').textContent =
                `Savings ${bd.savings_rate.points}/25 • Budget ${bd.budget_usage.points}/25 • Consistency ${bd.spending_consistency.points}/25 • Goals ${bd.goal_progress.points}/25`;

            renderChart('chart-income-expense', {
                type: 'bar',
                data: {
                    labels: d.monthly_series.map(m => m.month),
                    datasets: [
                        { label: 'Income', data: d.monthly_series.map(m => m.income), backgroundColor: '#22D3EE', borderRadius: 6 },
                        { label: 'Expenses', data: d.monthly_series.map(m => m.expenses), backgroundColor: '#8B5CF6', borderRadius: 6 }
                    ]
                },
                options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { labels: { color: '#94A3B8' } } }, scales: { x: { ticks: { color: '#94A3B8' } }, y: { ticks: { color: '#94A3B8' } } } }
            });

            renderChart('chart-category-dist', {
                type: 'doughnut',
                data: {
                    labels: d.category_distribution.length ? d.category_distribution.map(c => c.category) : ['No Expenses'],
                    datasets: [{
                        data: d.category_distribution.length ? d.category_distribution.map(c => c.total) : [1],
                        backgroundColor: ['#8B5CF6', '#22D3EE', '#10B981', '#F59E0B', '#F43F5E', '#6366F1', '#EC4899', '#14B8A6']
                    }]
                },
                options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: 'right', labels: { color: '#94A3B8' } } } }
            });

            renderChart('chart-spending-trend', {
                type: 'line',
                data: {
                    labels: d.spending_trend.map(t => t.date.slice(5)),
                    datasets: [{
                        label: 'Daily Spend',
                        data: d.spending_trend.map(t => t.amount),
                        borderColor: '#22D3EE',
                        backgroundColor: 'rgba(34, 211, 238, 0.12)',
                        fill: true, tension: 0.35
                    }]
                },
                options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { labels: { color: '#94A3B8' } } }, scales: { x: { ticks: { color: '#94A3B8' } }, y: { ticks: { color: '#94A3B8' } } } }
            });

            const recentEl = document.getElementById('dash-recent-tx');
            recentEl.innerHTML = d.recent_transactions.length
                ? d.recent_transactions.map(t => `
                    <div class="list-row">
                        <div>
                            <strong>${escapeHtml(t.description)}</strong>
                            <div class="secondary-text">${escapeHtml(t.category)} • ${t.transaction_date} • ${escapeHtml(t.payment_method)}</div>
                        </div>
                        <strong class="${t.transaction_type === 'income' ? 'text-emerald' : 'text-rose'}">
                            ${t.transaction_type === 'income' ? '+' : '-'}${fmt(t.amount)}
                        </strong>
                    </div>
                `).join('')
                : '<p class="secondary-text">No transactions recorded yet.</p>';
        } catch (err) {
            toast(err.message, true);
        }
    }

    // ---- 2. TRANSACTIONS ----
    async function loadTransactions() {
        const params = new URLSearchParams({
            q: document.getElementById('tx-search').value,
            category: document.getElementById('tx-filter-category').value,
            payment_method: document.getElementById('tx-filter-method').value,
            date_from: document.getElementById('tx-filter-from').value,
            date_to: document.getElementById('tx-filter-to').value,
        });
        const data = await api(`/api/transactions?${params.toString()}`);
        const tbody = document.getElementById('tx-table-body');
        tbody.innerHTML = data.transactions.length
            ? data.transactions.map(t => `
                <tr>
                    <td>${t.transaction_date}</td>
                    <td><strong>${escapeHtml(t.description)}</strong>${t.merchant ? `<div class="secondary-text">${escapeHtml(t.merchant)}</div>` : ''}</td>
                    <td><span class="badge">${escapeHtml(t.category)}</span></td>
                    <td>${escapeHtml(t.payment_method)}</td>
                    <td><span class="badge badge-cyan">${escapeHtml(t.source)}</span></td>
                    <td class="${t.transaction_type === 'income' ? 'text-emerald' : 'text-rose'}">
                        ${t.transaction_type === 'income' ? '+' : '-'}${fmt(t.amount)}
                    </td>
                    <td>
                        <button class="icon-btn" onclick='window.editTx(${JSON.stringify(t)})' title="Edit"><i data-lucide="pencil"></i></button>
                        <button class="icon-btn text-rose" onclick="window.deleteTx(${t.id})" title="Delete"><i data-lucide="trash-2"></i></button>
                    </td>
                </tr>
            `).join('')
            : '<tr><td colspan="7" class="secondary-text">No matching transactions.</td></tr>';
        lucide.createIcons();
    }

    ['tx-search', 'tx-filter-category', 'tx-filter-method', 'tx-filter-from', 'tx-filter-to'].forEach(id => {
        document.getElementById(id).addEventListener('input', loadTransactions);
    });

    document.getElementById('tx-export-csv').addEventListener('click', () => {
        window.location.href = '/api/transactions/export/csv';
    });

    // Modal
    const txModal = document.getElementById('tx-modal');
    function openTxModal(tx = null) {
        document.getElementById('tx-edit-id').value = tx ? tx.id : '';
        document.getElementById('tx-modal-title').textContent = tx ? 'Edit Transaction' : 'Add Transaction';
        document.getElementById('tx-type').value = tx ? tx.transaction_type : 'expense';
        document.getElementById('tx-amount').value = tx ? tx.amount : '';
        document.getElementById('tx-description').value = tx ? tx.description : '';
        document.getElementById('tx-merchant').value = tx ? (tx.merchant || '') : '';
        document.getElementById('tx-category').value = tx ? tx.category : 'Food';
        document.getElementById('tx-method').value = tx ? tx.payment_method : 'UPI';
        document.getElementById('tx-date').value = tx ? tx.transaction_date : new Date().toISOString().slice(0, 10);
        document.getElementById('tx-notes').value = tx ? (tx.notes || '') : '';
        document.getElementById('tx-cat-hint').textContent = '';
        txModal.classList.remove('hidden');
    }

    document.getElementById('quick-add-tx-btn').addEventListener('click', () => openTxModal());
    document.getElementById('tx-modal-close').addEventListener('click', () => txModal.classList.add('hidden'));

    let suggestTimer = null;
    async function triggerSuggestCategory() {
        if (document.getElementById('tx-edit-id').value) return;
        clearTimeout(suggestTimer);
        suggestTimer = setTimeout(async () => {
            try {
                const res = await api('/api/transactions/suggest-category', {
                    method: 'POST',
                    body: JSON.stringify({
                        description: document.getElementById('tx-description').value,
                        merchant: document.getElementById('tx-merchant').value,
                        transaction_type: document.getElementById('tx-type').value,
                    })
                });
                document.getElementById('tx-category').value = res.suggested_category;
                document.getElementById('tx-cat-hint').textContent = '(Suggested)';
            } catch (_) {}
        }, 250);
    }
    document.getElementById('tx-description').addEventListener('input', triggerSuggestCategory);
    document.getElementById('tx-merchant').addEventListener('input', triggerSuggestCategory);

    document.getElementById('tx-modal-form').addEventListener('submit', async (e) => {
        e.preventDefault();
        const editId = document.getElementById('tx-edit-id').value;
        const payload = {
            transaction_type: document.getElementById('tx-type').value,
            amount: document.getElementById('tx-amount').value,
            description: document.getElementById('tx-description').value,
            merchant: document.getElementById('tx-merchant').value,
            category: document.getElementById('tx-category').value,
            payment_method: document.getElementById('tx-method').value,
            transaction_date: document.getElementById('tx-date').value,
            notes: document.getElementById('tx-notes').value,
        };
        try {
            if (editId) {
                await api(`/api/transactions/${editId}`, { method: 'PUT', body: JSON.stringify(payload) });
                toast('Transaction updated');
            } else {
                await api('/api/transactions', { method: 'POST', body: JSON.stringify(payload) });
                toast('Transaction added');
            }
            txModal.classList.add('hidden');
            loadSection(state.currentSection);
        } catch (err) {
            toast(err.message, true);
        }
    });

    window.editTx = (tx) => openTxModal(tx);
    window.deleteTx = async (id) => {
        if (!confirm('Delete this transaction?')) return;
        await api(`/api/transactions/${id}`, { method: 'DELETE' });
        toast('Transaction deleted');
        loadTransactions();
    };

    // ---- 3. BUDGETS ----
    async function loadBudgets() {
        const b = await api('/api/budgets');
        document.getElementById('budget-summary-box').innerHTML = `
            <div class="list-row"><span>Monthly Budget</span><strong>${fmt(b.monthly_budget)}</strong></div>
            <div class="list-row mt-8"><span>Spent This Month</span><strong>${fmt(b.monthly_expenses)} (${b.budget_percentage}%)</strong></div>
            <div class="list-row mt-8"><span>Remaining Budget</span><strong>${fmt(b.remaining_budget)}</strong></div>
            <div class="list-row mt-8"><span>Daily Spending Allowance</span><strong class="text-cyan">${fmt(b.daily_allowance)}/day</strong></div>
        `;
        document.getElementById('budget-prediction-box').innerHTML = `
            <strong>Predictive Budget Monitor:</strong> ${escapeHtml(b.prediction.explanation)}
            ${b.prediction.will_exceed ? '<div class="text-rose mt-8">Projected to exceed monthly budget!</div>' : '<div class="text-emerald mt-8">On track to stay within budget.</div>'}
        `;
        document.getElementById('category-budgets-list').innerHTML = b.category_budgets.length
            ? b.category_budgets.map(cb => `
                <div class="list-row">
                    <div style="flex:1">
                        <strong>${escapeHtml(cb.category)}</strong> — ${fmt(cb.spent)} / ${fmt(cb.limit)} (${cb.percentage}%)
                        <div class="progress-track"><div class="progress-fill" style="width:${cb.percentage}%"></div></div>
                    </div>
                    <button class="icon-btn text-rose" onclick="window.deleteCatBudget(${cb.id})"><i data-lucide="trash-2"></i></button>
                </div>
            `).join('')
            : '<p class="secondary-text">No category budgets configured.</p>';

        document.getElementById('budget-history-list').innerHTML = b.history.length
            ? b.history.map(h => `<div class="list-row"><span>${h.month}</span><strong>${fmt(h.amount)}</strong></div>`).join('')
            : '<p class="secondary-text">No budget history yet.</p>';
        lucide.createIcons();
    }

    document.getElementById('monthly-budget-form').addEventListener('submit', async (e) => {
        e.preventDefault();
        await api('/api/budgets', {
            method: 'POST',
            body: JSON.stringify({ amount: document.getElementById('monthly-budget-input').value })
        });
        toast('Monthly budget saved');
        loadBudgets();
    });

    document.getElementById('category-budget-form').addEventListener('submit', async (e) => {
        e.preventDefault();
        await api('/api/budgets/categories', {
            method: 'POST',
            body: JSON.stringify({
                category: document.getElementById('cat-budget-name').value,
                amount: document.getElementById('cat-budget-amount').value,
            })
        });
        toast('Category budget saved');
        loadBudgets();
    });

    window.deleteCatBudget = async (id) => {
        await api(`/api/budgets/categories/${id}`, { method: 'DELETE' });
        toast('Category budget removed');
        loadBudgets();
    };

    // ---- 4. ANALYTICS ----
    const monthPicker = document.getElementById('analytics-month-picker');
    monthPicker.value = new Date().toISOString().slice(0, 7);
    monthPicker.addEventListener('change', loadAnalytics);

    async function loadAnalytics() {
        const m = monthPicker.value || new Date().toISOString().slice(0, 7);
        const a = await api(`/api/analytics?month=${m}`);
        const topCat = a.highest_spending_category;
        document.getElementById('analytics-highlights').innerHTML = `
            <div class="kpi-card"><div class="kpi-label">Current Month Expense</div><div class="kpi-value">${fmt(a.comparison.current_expense)}</div></div>
            <div class="kpi-card"><div class="kpi-label">Previous Month (${a.prev_month})</div><div class="kpi-value">${fmt(a.comparison.previous_expense)}</div><div class="kpi-sub">Change: ${a.comparison.expense_change_pct}%</div></div>
            <div class="kpi-card"><div class="kpi-label">Highest Spending Category</div><div class="kpi-value">${topCat ? escapeHtml(topCat.category) : '—'}</div><div class="kpi-sub">${topCat ? fmt(topCat.total) : 'No expenses'}</div></div>
        `;

        renderChart('chart-analytics-daily', {
            type: 'bar',
            data: {
                labels: a.daily.map(d => d.date.slice(5)),
                datasets: [{ label: 'Daily Expense', data: a.daily.map(d => d.expense), backgroundColor: '#8B5CF6', borderRadius: 4 }]
            },
            options: { responsive: true, maintainAspectRatio: false, scales: { x: { ticks: { color: '#94A3B8' } }, y: { ticks: { color: '#94A3B8' } } } }
        });

        renderChart('chart-analytics-weekly', {
            type: 'line',
            data: {
                labels: a.weekly.map(w => w.week),
                datasets: [{ label: 'Weekly Expense', data: a.weekly.map(w => w.expense), borderColor: '#22D3EE', tension: 0.3 }]
            },
            options: { responsive: true, maintainAspectRatio: false, scales: { x: { ticks: { color: '#94A3B8' } }, y: { ticks: { color: '#94A3B8' } } } }
        });

        renderChart('chart-analytics-annual', {
            type: 'bar',
            data: {
                labels: a.annual.map(x => x.month),
                datasets: [
                    { label: 'Income', data: a.annual.map(x => x.income), backgroundColor: '#10B981', borderRadius: 4 },
                    { label: 'Expenses', data: a.annual.map(x => x.expense), backgroundColor: '#F43F5E', borderRadius: 4 }
                ]
            },
            options: { responsive: true, maintainAspectRatio: false, scales: { x: { ticks: { color: '#94A3B8' } }, y: { ticks: { color: '#94A3B8' } } } }
        });
    }

    document.getElementById('analytics-export-csv').addEventListener('click', () => {
        window.location.href = '/api/analytics/export/csv';
    });
    document.getElementById('analytics-export-pdf').addEventListener('click', () => {
        const m = monthPicker.value || new Date().toISOString().slice(0, 7);
        window.location.href = `/api/analytics/export/pdf?month=${m}`;
    });

    // ---- 5. SAVINGS GOALS ----
    async function loadGoals() {
        const data = await api('/api/goals');
        const grid = document.getElementById('goals-grid');
        grid.innerHTML = data.goals.length
            ? data.goals.map(g => `
                <div class="kpi-card">
                    <div class="card-header">
                        <h3>${escapeHtml(g.name)}</h3>
                        <button class="icon-btn text-rose" onclick="window.deleteGoal(${g.id})"><i data-lucide="trash-2"></i></button>
                    </div>
                    <div class="kpi-value mt-8">${fmt(g.current_amount)} <span class="score-max">/ ${fmt(g.target_amount)}</span></div>
                    <div class="progress-track"><div class="progress-fill" style="width:${g.progress_percentage}%"></div></div>
                    <div class="kpi-sub">${g.progress_percentage}% • Target: ${g.target_date}</div>
                    <div class="kpi-sub text-cyan">Recommended: ${fmt(g.recommended_monthly_savings)}/mo</div>
                    <button class="btn btn-secondary btn-sm mt-12" onclick="window.contributeGoal(${g.id})">+ Add Savings</button>
                </div>
            `).join('')
            : '<p class="secondary-text">No savings goals yet. Create one above!</p>';
        lucide.createIcons();
    }

    document.getElementById('goal-form').addEventListener('submit', async (e) => {
        e.preventDefault();
        await api('/api/goals', {
            method: 'POST',
            body: JSON.stringify({
                name: document.getElementById('goal-name').value,
                target_amount: document.getElementById('goal-target').value,
                current_amount: document.getElementById('goal-current').value || 0,
                target_date: document.getElementById('goal-date').value,
            })
        });
        toast('Savings goal created');
        e.target.reset();
        loadGoals();
    });

    window.contributeGoal = async (id) => {
        const val = prompt('Amount to add to this goal (₹):');
        if (!val || Number(val) <= 0) return;
        await api(`/api/goals/${id}`, { method: 'PUT', body: JSON.stringify({ add_amount: Number(val) }) });
        toast('Goal updated');
        loadGoals();
    };
    window.deleteGoal = async (id) => {
        await api(`/api/goals/${id}`, { method: 'DELETE' });
        toast('Goal deleted');
        loadGoals();
    };

    // ---- 6. SUBSCRIPTIONS ----
    async function loadSubscriptions() {
        const data = await api('/api/subscriptions');
        document.getElementById('subs-monthly-est').textContent = `Est. Monthly: ${fmt(data.estimated_monthly_total)}`;
        const banner = document.getElementById('subs-reminders-banner');
        if (data.upcoming_reminders.length) {
            banner.textContent = `Upcoming within 7 days: ${data.upcoming_reminders.map(s => `${s.name} (${fmt(s.amount)} on ${s.next_payment_date})`).join(', ')}`;
            banner.classList.remove('hidden');
        } else {
            banner.classList.add('hidden');
        }
        document.getElementById('subs-list').innerHTML = data.subscriptions.length
            ? data.subscriptions.map(s => `
                <div class="list-row">
                    <div>
                        <strong>${escapeHtml(s.name)}</strong> <span class="badge">${escapeHtml(s.frequency)}</span>
                        ${s.due_soon ? '<span class="badge badge-warn">Due Soon</span>' : ''}
                        <div class="secondary-text">Next: ${s.next_payment_date} • ${escapeHtml(s.category)} • ${s.is_active ? 'Active' : 'Paused'}</div>
                    </div>
                    <div class="btn-group">
                        <strong>${fmt(s.amount)}</strong>
                        <button class="btn btn-secondary btn-sm" onclick="window.toggleSub(${s.id}, ${s.is_active ? 0 : 1})">${s.is_active ? 'Pause' : 'Resume'}</button>
                        <button class="icon-btn text-rose" onclick="window.deleteSub(${s.id})"><i data-lucide="trash-2"></i></button>
                    </div>
                </div>
            `).join('')
            : '<p class="secondary-text">No subscriptions added yet.</p>';
        lucide.createIcons();
    }

    document.getElementById('sub-form').addEventListener('submit', async (e) => {
        e.preventDefault();
        await api('/api/subscriptions', {
            method: 'POST',
            body: JSON.stringify({
                name: document.getElementById('sub-name').value,
                amount: document.getElementById('sub-amount').value,
                frequency: document.getElementById('sub-frequency').value,
                next_payment_date: document.getElementById('sub-next-date').value,
                category: document.getElementById('sub-category').value,
            })
        });
        toast('Subscription added');
        e.target.reset();
        loadSubscriptions();
    });
    window.toggleSub = async (id, active) => {
        await api(`/api/subscriptions/${id}`, { method: 'PUT', body: JSON.stringify({ is_active: Boolean(active) }) });
        loadSubscriptions();
    };
    window.deleteSub = async (id) => {
        await api(`/api/subscriptions/${id}`, { method: 'DELETE' });
        loadSubscriptions();
    };

    // ---- 7. AI ASSISTANT ----
    async function askAi(question) {
        const log = document.getElementById('ai-chat-log');
        const uMsg = document.createElement('div');
        uMsg.className = 'chat-msg chat-user';
        uMsg.textContent = question;
        log.appendChild(uMsg);

        const res = await api('/api/ai/ask', { method: 'POST', body: JSON.stringify({ question }) });
        const bMsg = document.createElement('div');
        bMsg.className = 'chat-msg chat-bot';
        bMsg.innerHTML = `${escapeHtml(res.answer).replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')}`
            + (res.projection ? `<div class="mt-8 text-cyan">${escapeHtml(res.projection).replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')}</div>` : '');
        log.appendChild(bMsg);
        log.scrollTop = log.scrollHeight;
    }

    document.getElementById('ai-chat-form').addEventListener('submit', (e) => {
        e.preventDefault();
        const input = document.getElementById('ai-question-input');
        const q = input.value.trim();
        if (!q) return;
        input.value = '';
        askAi(q);
    });
    document.querySelectorAll('.ai-prompt-chip').forEach(btn => {
        btn.addEventListener('click', () => askAi(btn.textContent));
    });

    // ---- 8. PAYMENT INTEGRATIONS ----
    async function loadIntegrations() {
        const status = await api('/api/mobile/status');
        const paused = Boolean(status.settings?.monitoring_paused);
        const last = status.last_detected_transaction;
        document.getElementById('integration-controls').innerHTML = `
            <div class="list-row">
                <span>Monitoring Status</span>
                <button class="btn btn-sm ${paused ? 'btn-primary' : 'btn-secondary'}" onclick="window.toggleMonitoring(${!paused})">
                    ${paused ? 'Resume Monitoring' : 'Pause Monitoring'}
                </button>
            </div>
            <div class="list-row mt-8">
                <span>Last Detected Notification Tx</span>
                <strong>${last ? `${escapeHtml(last.merchant || last.description)} (${fmt(last.amount)})` : 'None yet'}</strong>
            </div>
            <div class="list-stack mt-12">
                ${status.apps.map(a => `
                    <div class="list-row">
                        <span>${escapeHtml(a.app_name)}</span>
                        <span class="badge ${a.is_enabled ? 'badge-cyan' : ''}">${a.is_enabled ? 'Enabled' : 'Disabled'}</span>
                    </div>
                `).join('')}
            </div>
            <button class="btn btn-danger-outline btn-sm mt-12" onclick="window.disconnectIntegrations()">Disconnect Integration</button>
        `;

        const pending = await api('/api/mobile/transactions/pending');
        document.getElementById('pending-reviews-list').innerHTML = pending.pending.length
            ? pending.pending.map(p => `
                <div class="list-row">
                    <div>
                        <strong>${escapeHtml(p.merchant || p.app_name)}</strong> (${escapeHtml(p.app_name)})
                        ${p.is_duplicate ? '<span class="badge badge-warn">Possible Duplicate</span>' : ''}
                        <div class="secondary-text">${fmt(p.amount)} • Suggested: ${escapeHtml(p.suggested_category)} • ${p.transaction_date}</div>
                    </div>
                    <div class="btn-group">
                        <button class="btn btn-primary btn-sm" onclick="window.confirmPending(${p.id})">Confirm</button>
                        <button class="btn btn-danger-outline btn-sm" onclick="window.rejectPending(${p.id})">Reject</button>
                    </div>
                </div>
            `).join('')
            : '<p class="secondary-text">No pending notifications awaiting review.</p>';
    }

    document.getElementById('test-notif-form').addEventListener('submit', async (e) => {
        e.preventDefault();
        try {
            await api('/api/mobile/transactions/review', {
                method: 'POST',
                body: JSON.stringify({
                    app_name: document.getElementById('notif-app').value,
                    merchant: document.getElementById('notif-merchant').value,
                    amount: document.getElementById('notif-amount').value,
                    reference_id: document.getElementById('notif-ref').value,
                })
            });
            toast('Added to notification review queue');
            loadIntegrations();
        } catch (err) { toast(err.message, true); }
    });

    window.toggleMonitoring = async (pause) => {
        await api('/api/mobile/status', { method: 'PUT', body: JSON.stringify({ monitoring_paused: pause }) });
        loadIntegrations();
    };
    window.disconnectIntegrations = async () => {
        await api('/api/mobile/status', { method: 'PUT', body: JSON.stringify({ disconnect: true }) });
        toast('Integrations disconnected');
        loadIntegrations();
    };
    window.confirmPending = async (id) => {
        await api('/api/mobile/transactions/confirm', { method: 'POST', body: JSON.stringify({ pending_id: id }) });
        toast('Transaction confirmed & saved');
        loadIntegrations();
    };
    window.rejectPending = async (id) => {
        await api('/api/mobile/transactions/reject', { method: 'POST', body: JSON.stringify({ pending_id: id }) });
        toast('Notification rejected');
        loadIntegrations();
    };

    // ---- 9. SECURITY & PRIVACY ----
    async function loadSecurity() {
        const data = await api('/api/auth/sessions');
        document.getElementById('active-sessions-list').innerHTML = data.sessions.map(s => `
            <div class="list-row">
                <div>
                    <strong>${escapeHtml(s.device_name)}</strong> ${s.is_current ? '<span class="badge badge-cyan">Current</span>' : ''}
                    <div class="secondary-text">IP: ${escapeHtml(s.ip_address || 'local')} • Created: ${s.created_at.slice(0, 16)}</div>
                </div>
                ${s.is_current ? '' : `<button class="btn btn-danger-outline btn-sm" onclick="window.revokeSession(${s.id})">Revoke</button>`}
            </div>
        `).join('');
    }
    window.revokeSession = async (id) => {
        await api(`/api/auth/sessions/${id}/revoke`, { method: 'POST' });
        toast('Session revoked');
        loadSecurity();
    };
    document.getElementById('change-password-form').addEventListener('submit', async (e) => {
        e.preventDefault();
        try {
            await api('/api/auth/change-password', {
                method: 'POST',
                body: JSON.stringify({
                    current_password: document.getElementById('cp-current').value,
                    new_password: document.getElementById('cp-new').value,
                })
            });
            toast('Password updated');
            e.target.reset();
        } catch (err) { toast(err.message, true); }
    });
    document.getElementById('privacy-export-json').addEventListener('click', () => { window.location.href = '/api/privacy/export'; });
    document.getElementById('privacy-export-enc').addEventListener('click', () => { window.location.href = '/api/sync/backup'; });
    document.getElementById('privacy-delete-records').addEventListener('click', async () => {
        if (!confirm('Permanently delete ALL your transactions, budgets, goals, and subscriptions?')) return;
        await api('/api/privacy/delete-records', { method: 'POST' });
        toast('All financial records deleted');
    });
    document.getElementById('privacy-delete-account').addEventListener('click', async () => {
        if (!confirm('Permanently delete your account and all data? This cannot be undone.')) return;
        await api('/api/privacy/delete-account', { method: 'POST' });
        showAuthScreen();
    });

    // ---- 10. SETTINGS ----
    async function loadSettings() {
        const data = await api('/api/settings');
        const s = data.settings || {};
        document.getElementById('set-currency').value = s.currency || 'INR';
        document.getElementById('set-ai-provider').value = s.ai_provider || 'local';
        document.getElementById('set-ai-enabled').checked = Boolean(s.ai_enabled);
        document.getElementById('set-cloud-sync').checked = Boolean(s.cloud_sync_enabled);
        document.getElementById('set-biometric').checked = Boolean(s.biometric_lock_enabled);
        document.getElementById('set-income-track').checked = Boolean(s.income_notification_tracking);
    }
    document.getElementById('settings-form').addEventListener('submit', async (e) => {
        e.preventDefault();
        await api('/api/settings', {
            method: 'PUT',
            body: JSON.stringify({
                currency: document.getElementById('set-currency').value,
                ai_provider: document.getElementById('set-ai-provider').value,
                ai_enabled: document.getElementById('set-ai-enabled').checked,
                cloud_sync_enabled: document.getElementById('set-cloud-sync').checked,
                biometric_lock_enabled: document.getElementById('set-biometric').checked,
                income_notification_tracking: document.getElementById('set-income-track').checked,
            })
        });
        toast('Settings saved');
    });

    function escapeHtml(str) {
        return String(str || '').replace(/[&<>"']/g, m => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
    }

    // ---- INIT ----
    lucide.createIcons();
    if (document.body.dataset.authenticated === 'true') {
        api('/api/auth/me').then(d => showAppShell(d.user)).catch(() => showAuthScreen());
    }
})();
