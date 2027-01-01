import io
import csv
import calendar
from datetime import date, datetime, timedelta
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet


def _month_str(d: date) -> str:
    return d.strftime('%Y-%m')


def _previous_month(month: str) -> str:
    year, mon = map(int, month.split('-'))
    if mon == 1:
        return f"{year - 1:04d}-12"
    return f"{year:04d}-{mon - 1:02d}"


def compute_dashboard_summary(conn, user_id: int, month: str = None):
    """Compute comprehensive dashboard metrics, charts, budget prediction, and health score."""
    today = date.today()
    month = month or _month_str(today)
    prev_month = _previous_month(month)

    totals = conn.execute(
        '''SELECT
             COALESCE(SUM(CASE WHEN transaction_type = 'income' THEN amount ELSE 0 END), 0) AS total_income,
             COALESCE(SUM(CASE WHEN transaction_type = 'expense' THEN amount ELSE 0 END), 0) AS total_expenses
           FROM transactions WHERE user_id = ? AND is_deleted = 0''',
        (user_id,)
    ).fetchone()

    total_income = float(totals['total_income'])
    total_expenses = float(totals['total_expenses'])
    balance = total_income - total_expenses

    month_totals = conn.execute(
        '''SELECT
             COALESCE(SUM(CASE WHEN transaction_type = 'income' THEN amount ELSE 0 END), 0) AS m_income,
             COALESCE(SUM(CASE WHEN transaction_type = 'expense' THEN amount ELSE 0 END), 0) AS m_expenses
           FROM transactions
           WHERE user_id = ? AND is_deleted = 0 AND transaction_date LIKE ?''',
        (user_id, f'{month}%')
    ).fetchone()

    monthly_income = float(month_totals['m_income'])
    monthly_expenses = float(month_totals['m_expenses'])
    monthly_savings = monthly_income - monthly_expenses
    savings_percentage = (monthly_savings / monthly_income * 100.0) if monthly_income > 0 else 0.0

    budget_row = conn.execute(
        'SELECT amount FROM budgets WHERE user_id = ? AND month = ?',
        (user_id, month)
    ).fetchone()
    budget_amount = float(budget_row['amount']) if budget_row else 0.0
    remaining_budget = budget_amount - monthly_expenses
    budget_percentage = min((monthly_expenses / budget_amount * 100.0), 100.0) if budget_amount > 0 else 0.0

    # Budget alert level
    budget_alert = None
    if budget_amount > 0:
        raw_pct = (monthly_expenses / budget_amount) * 100.0
        if raw_pct >= 100:
            budget_alert = {'level': 'critical', 'threshold': 100, 'message': 'Budget exceeded (100%+ used).'}
        elif raw_pct >= 80:
            budget_alert = {'level': 'warning', 'threshold': 80, 'message': 'Warning: 80%+ of monthly budget used.'}
        elif raw_pct >= 50:
            budget_alert = {'level': 'info', 'threshold': 50, 'message': '50%+ of monthly budget used.'}

    # Daily allowance & predictive budget monitoring
    year, mon = map(int, month.split('-'))
    days_in_month = calendar.monthrange(year, mon)[1]
    if month == _month_str(today):
        elapsed_days = max(today.day, 1)
    else:
        elapsed_days = days_in_month
    remaining_days = max(days_in_month - elapsed_days, 0)
    daily_allowance = (remaining_budget / remaining_days) if (budget_amount > 0 and remaining_days > 0) else 0.0
    daily_burn_rate = monthly_expenses / elapsed_days
    projected_monthly_spend = round(daily_burn_rate * days_in_month, 2)
    will_exceed = bool(budget_amount > 0 and projected_monthly_spend > budget_amount)
    prediction_explanation = (
        f"Based on ₹{monthly_expenses:,.2f} spent over {elapsed_days} day(s) "
        f"(avg ₹{daily_burn_rate:,.2f}/day), projected {days_in_month}-day spend is "
        f"₹{projected_monthly_spend:,.2f}"
        + (f" vs budget ₹{budget_amount:,.2f}." if budget_amount > 0 else " (no monthly budget set).")
    )

    # Category distribution (current month expenses)
    cat_rows = conn.execute(
        '''SELECT category, SUM(amount) AS total
           FROM transactions
           WHERE user_id = ? AND is_deleted = 0 AND transaction_type = 'expense'
             AND transaction_date LIKE ?
           GROUP BY category ORDER BY total DESC''',
        (user_id, f'{month}%')
    ).fetchall()
    category_distribution = [{'category': r['category'], 'total': round(float(r['total']), 2)} for r in cat_rows]

    # Monthly income vs expenses (last 6 months)
    monthly_series = []
    cur_y, cur_m = year, mon
    months_list = []
    for _ in range(6):
        months_list.append(f"{cur_y:04d}-{cur_m:02d}")
        cur_m -= 1
        if cur_m == 0:
            cur_m = 12
            cur_y -= 1
    months_list.reverse()

    for m_key in months_list:
        r = conn.execute(
            '''SELECT
                 COALESCE(SUM(CASE WHEN transaction_type = 'income' THEN amount ELSE 0 END), 0) AS inc,
                 COALESCE(SUM(CASE WHEN transaction_type = 'expense' THEN amount ELSE 0 END), 0) AS exp
               FROM transactions WHERE user_id = ? AND is_deleted = 0 AND transaction_date LIKE ?''',
            (user_id, f'{m_key}%')
        ).fetchone()
        monthly_series.append({
            'month': m_key,
            'income': round(float(r['inc']), 2),
            'expenses': round(float(r['exp']), 2),
            'savings': round(float(r['inc']) - float(r['exp']), 2)
        })

    # Spending trend (last 14 days)
    start_14 = (today - timedelta(days=13)).isoformat()
    daily_rows = conn.execute(
        '''SELECT transaction_date AS day, SUM(amount) AS total
           FROM transactions
           WHERE user_id = ? AND is_deleted = 0 AND transaction_type = 'expense'
             AND transaction_date >= ?
           GROUP BY transaction_date ORDER BY transaction_date ASC''',
        (user_id, start_14)
    ).fetchall()
    daily_map = {r['day']: float(r['total']) for r in daily_rows}
    spending_trend = []
    for i in range(14):
        d_str = (today - timedelta(days=13 - i)).isoformat()
        spending_trend.append({'date': d_str, 'amount': round(daily_map.get(d_str, 0.0), 2)})

    # Recent transactions
    recent_rows = conn.execute(
        '''SELECT id, uuid, description, amount, transaction_type, category,
                  payment_method, merchant, notes, transaction_date, source
           FROM transactions
           WHERE user_id = ? AND is_deleted = 0
           ORDER BY transaction_date DESC, id DESC LIMIT 8''',
        (user_id,)
    ).fetchall()
    recent_transactions = [dict(r) for r in recent_rows]

    # Financial Health Score (0-100) using transparent rules
    health_score = compute_financial_health_score(
        conn, user_id, monthly_income, monthly_expenses, budget_amount, spending_trend
    )

    # Upcoming subscriptions (next 7 days)
    next_7 = (today + timedelta(days=7)).isoformat()
    upcoming_subs = conn.execute(
        '''SELECT id, name, amount, frequency, next_payment_date, category
           FROM subscriptions
           WHERE user_id = ? AND is_active = 1 AND next_payment_date <= ?
           ORDER BY next_payment_date ASC''',
        (user_id, next_7)
    ).fetchall()

    return {
        'month': month,
        'prev_month': prev_month,
        'total_income': round(total_income, 2),
        'total_expenses': round(total_expenses, 2),
        'balance': round(balance, 2),
        'monthly_income': round(monthly_income, 2),
        'monthly_expenses': round(monthly_expenses, 2),
        'monthly_savings': round(monthly_savings, 2),
        'savings_percentage': round(savings_percentage, 1),
        'budget_amount': round(budget_amount, 2),
        'remaining_budget': round(remaining_budget, 2),
        'budget_percentage': round(budget_percentage, 1),
        'budget_alert': budget_alert,
        'daily_allowance': round(max(daily_allowance, 0.0), 2),
        'prediction': {
            'projected_monthly_spend': projected_monthly_spend,
            'daily_burn_rate': round(daily_burn_rate, 2),
            'will_exceed': will_exceed,
            'explanation': prediction_explanation,
        },
        'category_distribution': category_distribution,
        'monthly_series': monthly_series,
        'spending_trend': spending_trend,
        'recent_transactions': recent_transactions,
        'upcoming_subscriptions': [dict(s) for s in upcoming_subs],
        'health_score': health_score,
    }


def compute_financial_health_score(conn, user_id: int, monthly_income: float,
                                   monthly_expenses: float, budget_amount: float,
                                   spending_trend: list):
    """
    Transparent, rule-based Financial Health Score (0-100).
    Not a certified financial assessment.
    Components (25 pts each):
      1. Savings Rate (up to 25 pts): >=20% savings rate earns full 25 pts.
      2. Budget Adherence (up to 25 pts): <=80% budget used earns 25 pts; >100% earns 5 pts.
      3. Spending Consistency (up to 25 pts): lower day-to-day variance earns more points.
      4. Goal Progress (up to 25 pts): average progress across active savings goals.
    """
    # 1. Savings rate (25 pts)
    if monthly_income > 0:
        sr = max((monthly_income - monthly_expenses) / monthly_income, 0.0)
        savings_pts = min(round((sr / 0.20) * 25.0, 1), 25.0)
    else:
        savings_pts = 0.0

    # 2. Budget adherence (25 pts)
    if budget_amount > 0:
        usage = monthly_expenses / budget_amount
        if usage <= 0.80:
            budget_pts = 25.0
        elif usage <= 1.0:
            budget_pts = round(25.0 - ((usage - 0.80) / 0.20) * 10.0, 1)
        else:
            budget_pts = max(round(15.0 - (usage - 1.0) * 15.0, 1), 0.0)
    else:
        budget_pts = 10.0  # neutral baseline when budget not configured

    # 3. Spending consistency (25 pts)
    amounts = [p['amount'] for p in spending_trend if p['amount'] > 0]
    if len(amounts) >= 2:
        mean_a = sum(amounts) / len(amounts)
        var_a = sum((x - mean_a) ** 2 for x in amounts) / len(amounts)
        cv = (var_a ** 0.5) / mean_a if mean_a > 0 else 0.0
        consistency_pts = max(round(25.0 * (1.0 - min(cv, 1.5) / 1.5), 1), 5.0)
    else:
        consistency_pts = 15.0

    # 4. Goal progress (25 pts)
    goals = conn.execute(
        'SELECT target_amount, current_amount FROM savings_goals WHERE user_id = ?',
        (user_id,)
    ).fetchall()
    if goals:
        avg_prog = sum(
            min(float(g['current_amount']) / float(g['target_amount']), 1.0)
            for g in goals if float(g['target_amount']) > 0
        ) / len(goals)
        goal_pts = round(avg_prog * 25.0, 1)
    else:
        goal_pts = 10.0

    total_score = int(round(min(max(savings_pts + budget_pts + consistency_pts + goal_pts, 0), 100)))

    return {
        'score': total_score,
        'breakdown': {
            'savings_rate': {'points': savings_pts, 'max': 25},
            'budget_usage': {'points': budget_pts, 'max': 25},
            'spending_consistency': {'points': consistency_pts, 'max': 25},
            'goal_progress': {'points': goal_pts, 'max': 25},
        },
        'disclaimer': 'Informational metric based on your recorded rules; not a certified financial assessment.'
    }


def compute_analytics_report(conn, user_id: int, month: str = None):
    """Detailed daily, weekly, monthly, annual, category, and MoM analytics."""
    today = date.today()
    month = month or _month_str(today)
    prev_month = _previous_month(month)
    year_str = month[:4]

    # Daily (current month)
    daily_rows = conn.execute(
        '''SELECT transaction_date AS date,
                  COALESCE(SUM(CASE WHEN transaction_type = 'expense' THEN amount ELSE 0 END), 0) AS expense,
                  COALESCE(SUM(CASE WHEN transaction_type = 'income' THEN amount ELSE 0 END), 0) AS income
           FROM transactions WHERE user_id = ? AND is_deleted = 0 AND transaction_date LIKE ?
           GROUP BY transaction_date ORDER BY transaction_date ASC''',
        (user_id, f'{month}%')
    ).fetchall()

    # Weekly (last 8 weeks)
    start_8w = (today - timedelta(days=55)).isoformat()
    week_expr = (
        "to_char(transaction_date::date, 'IYYY-\"W\"IW')"
        if getattr(conn, 'is_postgres', False)
        else "strftime('%Y-W%W', transaction_date)"
    )
    weekly_rows = conn.execute(
        f'''SELECT {week_expr} AS week,
                  COALESCE(SUM(CASE WHEN transaction_type = 'expense' THEN amount ELSE 0 END), 0) AS expense,
                  COALESCE(SUM(CASE WHEN transaction_type = 'income' THEN amount ELSE 0 END), 0) AS income
           FROM transactions WHERE user_id = ? AND is_deleted = 0 AND transaction_date >= ?
           GROUP BY week ORDER BY week ASC''',
        (user_id, start_8w)
    ).fetchall()

    # Annual (current year by month)
    annual_rows = conn.execute(
        '''SELECT substr(transaction_date, 1, 7) AS month,
                  COALESCE(SUM(CASE WHEN transaction_type = 'expense' THEN amount ELSE 0 END), 0) AS expense,
                  COALESCE(SUM(CASE WHEN transaction_type = 'income' THEN amount ELSE 0 END), 0) AS income
           FROM transactions WHERE user_id = ? AND is_deleted = 0 AND transaction_date LIKE ?
           GROUP BY substr(transaction_date, 1, 7) ORDER BY month ASC''',
        (user_id, f'{year_str}%')
    ).fetchall()

    # Category-wise for selected month
    cat_rows = conn.execute(
        '''SELECT category, COUNT(*) AS count, SUM(amount) AS total
           FROM transactions
           WHERE user_id = ? AND is_deleted = 0 AND transaction_type = 'expense' AND transaction_date LIKE ?
           GROUP BY category ORDER BY total DESC''',
        (user_id, f'{month}%')
    ).fetchall()
    categories = [dict(r) for r in cat_rows]
    highest_category = categories[0] if categories else None

    # Previous month comparison
    cur_m = conn.execute(
        '''SELECT
             COALESCE(SUM(CASE WHEN transaction_type = 'income' THEN amount ELSE 0 END), 0) AS income,
             COALESCE(SUM(CASE WHEN transaction_type = 'expense' THEN amount ELSE 0 END), 0) AS expense
           FROM transactions WHERE user_id = ? AND is_deleted = 0 AND transaction_date LIKE ?''',
        (user_id, f'{month}%')
    ).fetchone()
    prv_m = conn.execute(
        '''SELECT
             COALESCE(SUM(CASE WHEN transaction_type = 'income' THEN amount ELSE 0 END), 0) AS income,
             COALESCE(SUM(CASE WHEN transaction_type = 'expense' THEN amount ELSE 0 END), 0) AS expense
           FROM transactions WHERE user_id = ? AND is_deleted = 0 AND transaction_date LIKE ?''',
        (user_id, f'{prev_month}%')
    ).fetchone()

    cur_exp = float(cur_m['expense'])
    prv_exp = float(prv_m['expense'])
    exp_change_pct = ((cur_exp - prv_exp) / prv_exp * 100.0) if prv_exp > 0 else 0.0

    return {
        'month': month,
        'prev_month': prev_month,
        'daily': [dict(r) for r in daily_rows],
        'weekly': [dict(r) for r in weekly_rows],
        'annual': [dict(r) for r in annual_rows],
        'categories': categories,
        'highest_spending_category': highest_category,
        'comparison': {
            'current_income': round(float(cur_m['income']), 2),
            'current_expense': round(cur_exp, 2),
            'previous_income': round(float(prv_m['income']), 2),
            'previous_expense': round(prv_exp, 2),
            'expense_change_pct': round(exp_change_pct, 1),
        }
    }


def generate_transactions_csv(rows) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        'ID', 'UUID', 'Date', 'Description', 'Merchant', 'Category',
        'Type', 'Amount', 'Payment Method', 'Source', 'Notes', 'Created At'
    ])
    for r in rows:
        writer.writerow([
            r['id'], r['uuid'], r['transaction_date'], r['description'],
            r['merchant'], r['category'], r['transaction_type'],
            f"{float(r['amount']):.2f}", r['payment_method'], r['source'],
            r['notes'], r['created_at']
        ])
    return output.getvalue()


def generate_analytics_pdf(report: dict, username: str) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph(f"SpendWise Financial Report — {report['month']}", styles['Title']),
        Paragraph(f"Account: {username} | Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}", styles['Normal']),
        Spacer(1, 12),
        Paragraph("Month-over-Month Summary", styles['Heading2']),
    ]

    comp = report['comparison']
    summary_data = [
        ['Metric', 'Current Month', 'Previous Month'],
        ['Income', f"INR {comp['current_income']:,.2f}", f"INR {comp['previous_income']:,.2f}"],
        ['Expenses', f"INR {comp['current_expense']:,.2f}", f"INR {comp['previous_expense']:,.2f}"],
        ['Expense Change', f"{comp['expense_change_pct']:+.1f}%", '-'],
    ]
    t1 = Table(summary_data, colWidths=[160, 150, 150])
    t1.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#121D32')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('PADDING', (0, 0), (-1, -1), 6),
    ]))
    elements.extend([t1, Spacer(1, 16), Paragraph("Category Breakdown", styles['Heading2'])])

    cat_data = [['Category', 'Transactions', 'Total (INR)']]
    for c in report['categories']:
        cat_data.append([c['category'], str(c['count']), f"{float(c['total']):,.2f}"])
    if len(cat_data) == 1:
        cat_data.append(['No expenses recorded', '0', '0.00'])

    t2 = Table(cat_data, colWidths=[200, 120, 140])
    t2.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#8B5CF6')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('PADDING', (0, 0), (-1, -1), 6),
    ]))
    elements.append(t2)
    doc.build(elements)
    return buf.getvalue()
