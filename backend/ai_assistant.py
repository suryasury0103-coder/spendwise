import re
import json
import urllib.request
from datetime import date
from flask import current_app
from .analytics_engine import compute_dashboard_summary, _previous_month


def answer_financial_question(conn, user_id: int, question: str) -> dict:
    """
    Answer user financial questions strictly from authenticated user's DB records.
    Clearly separates calculated facts from projections/recommendations.
    """
    settings = conn.execute(
        'SELECT ai_enabled, ai_provider FROM user_settings WHERE user_id = ?',
        (user_id,)
    ).fetchone()
    if settings and not settings['ai_enabled']:
        return {
            'enabled': False,
            'answer': 'AI Financial Assistant is currently disabled in your Settings.',
            'facts': {},
            'projection': None,
            'provider': 'disabled'
        }

    q = (question or '').strip()
    q_low = q.lower()
    today = date.today()
    month = today.strftime('%Y-%m')
    prev_month = _previous_month(month)

    summary = compute_dashboard_summary(conn, user_id, month)

    # Exact category query: "how much did I spend on food this month?"
    matched_cat = None
    for cat in current_app.config['CATEGORIES']:
        if cat.lower() in q_low:
            matched_cat = cat
            break

    facts = {
        'month': month,
        'monthly_income': summary['monthly_income'],
        'monthly_expenses': summary['monthly_expenses'],
        'monthly_savings': summary['monthly_savings'],
        'balance': summary['balance'],
        'budget_amount': summary['budget_amount'],
        'remaining_budget': summary['remaining_budget'],
    }

    # Check if external AI provider is configured and selected
    provider = (settings['ai_provider'] if settings else 'local') or current_app.config.get('AI_PROVIDER', 'local')

    # Deterministic, exact SQL-backed response
    if matched_cat:
        row = conn.execute(
            '''SELECT COALESCE(SUM(amount), 0) AS total, COUNT(*) AS cnt
               FROM transactions
               WHERE user_id = ? AND is_deleted = 0 AND transaction_type = 'expense'
                 AND LOWER(category) = LOWER(?) AND transaction_date LIKE ?''',
            (user_id, matched_cat, f'{month}%')
        ).fetchone()
        cat_total = round(float(row['total']), 2)
        cat_cnt = int(row['cnt'])
        facts['category'] = matched_cat
        facts['category_spend'] = cat_total
        facts['category_count'] = cat_cnt
        answer = (
            f"**Calculated Fact:** In {month}, you spent **₹{cat_total:,.2f}** on **{matched_cat}** "
            f"across {cat_cnt} transaction(s)."
        )
        projection = None

    elif 'most' in q_low or 'highest' in q_low or 'top' in q_low:
        top = summary['category_distribution'][0] if summary['category_distribution'] else None
        if top:
            facts['top_category'] = top
            answer = (
                f"**Calculated Fact:** Your highest spending category in {month} is "
                f"**{top['category']}** at **₹{top['total']:,.2f}**."
            )
        else:
            answer = f"**Calculated Fact:** You have no recorded expenses in {month} yet."
        projection = None

    elif 'compare' in q_low or 'last month' in q_low or 'previous month' in q_low:
        prv = conn.execute(
            '''SELECT COALESCE(SUM(amount), 0) AS exp
               FROM transactions
               WHERE user_id = ? AND is_deleted = 0 AND transaction_type = 'expense'
                 AND transaction_date LIKE ?''',
            (user_id, f'{prev_month}%')
        ).fetchone()
        prev_exp = round(float(prv['exp']), 2)
        diff = round(summary['monthly_expenses'] - prev_exp, 2)
        facts['previous_month'] = prev_month
        facts['previous_month_expenses'] = prev_exp
        facts['difference'] = diff
        direction = 'more' if diff > 0 else 'less'
        answer = (
            f"**Calculated Fact:** This month ({month}) you spent **₹{summary['monthly_expenses']:,.2f}** "
            f"compared to **₹{prev_exp:,.2f}** last month ({prev_month}) — "
            f"**₹{abs(diff):,.2f} {direction}**."
        )
        projection = None

    elif 'exceed' in q_low or 'budget' in q_low:
        pred = summary['prediction']
        answer = (
            f"**Calculated Fact:** You have used **₹{summary['monthly_expenses']:,.2f}** "
            f"of your **₹{summary['budget_amount']:,.2f}** budget ({summary['budget_percentage']}%)."
        )
        projection = (
            f"**Projection:** {pred['explanation']} "
            + ("You are projected to **exceed** your budget." if pred['will_exceed'] else "You are projected to stay **within** your budget.")
        )

    elif 'afford' in q_low:
        nums = re.findall(r'[\d,]+(?:\.\d+)?', q)
        target_amt = float(nums[0].replace(',', '')) if nums else 0.0
        facts['requested_purchase'] = target_amt
        can_balance = summary['balance'] >= target_amt
        can_budget = summary['budget_amount'] == 0 or summary['remaining_budget'] >= target_amt
        answer = (
            f"**Calculated Fact:** Your current total balance is **₹{summary['balance']:,.2f}** "
            f"and your remaining monthly budget is **₹{summary['remaining_budget']:,.2f}**."
        )
        if target_amt > 0:
            if can_balance and can_budget:
                projection = f"**Assessment:** A ₹{target_amt:,.2f} purchase fits within both your current balance and remaining monthly budget."
            elif can_balance:
                projection = f"**Assessment:** Your balance covers ₹{target_amt:,.2f}, but it would exceed your remaining monthly budget by ₹{max(target_amt - summary['remaining_budget'], 0):,.2f}."
            else:
                projection = f"**Assessment:** Your current balance is ₹{target_amt - summary['balance']:,.2f} short of ₹{target_amt:,.2f}."
        else:
            projection = "Specify an amount (e.g., 'Can I afford ₹15,000?') for an affordability check."

    elif 'save' in q_low:
        answer = (
            f"**Calculated Fact:** In {month}, your net monthly savings so far are "
            f"**₹{summary['monthly_savings']:,.2f}** ({summary['savings_percentage']}% of monthly income)."
        )
        # 3-month average savings projection
        series = [m['savings'] for m in summary['monthly_series'][-3:] if m['income'] > 0 or m['expenses'] > 0]
        avg_save = round(sum(series) / len(series), 2) if series else summary['monthly_savings']
        projection = f"**Projection:** Based on your recent active months, your estimated monthly savings capacity is **₹{avg_save:,.2f}**."

    else:
        answer = (
            f"**Calculated Fact ({month}):** Income: **₹{summary['monthly_income']:,.2f}**, "
            f"Expenses: **₹{summary['monthly_expenses']:,.2f}**, "
            f"Current Balance: **₹{summary['balance']:,.2f}**, "
            f"Remaining Budget: **₹{summary['remaining_budget']:,.2f}**."
        )
        projection = "Ask me about category spending, budget risk, month-over-month comparisons, savings capacity, or purchase affordability."

    # Optional external LLM enrichment (only anonymized aggregated numbers, never raw PII)
    if provider == 'openai_compatible' and current_app.config.get('AI_API_URL') and current_app.config.get('AI_API_KEY'):
        try:
            llm_answer = _call_external_llm(q, facts)
            if llm_answer:
                answer = llm_answer
        except Exception:
            pass  # Graceful fallback to exact local engine

    return {
        'enabled': True,
        'answer': answer,
        'projection': projection,
        'facts': facts,
        'provider': provider
    }


def _call_external_llm(question: str, facts: dict) -> str:
    """Optional OpenAI-compatible chat completion using only aggregated facts."""
    url = current_app.config['AI_API_URL'].rstrip('/') + '/chat/completions'
    payload = json.dumps({
        'model': current_app.config.get('AI_MODEL') or 'gpt-4o-mini',
        'messages': [
            {
                'role': 'system',
                'content': (
                    'You are SpendWise AI. Use ONLY the provided JSON facts. '
                    'Never invent transactions. Clearly separate Calculated Facts from Projections.'
                )
            },
            {
                'role': 'user',
                'content': f"Facts: {json.dumps(facts)}\nQuestion: {question}"
            }
        ],
        'temperature': 0.2,
    }).encode('utf-8')

    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            'Content-Type': 'application/json',
            'Authorization': f"Bearer {current_app.config['AI_API_KEY']}"
        },
        method='POST'
    )
    with urllib.request.urlopen(req, timeout=8) as resp:
        data = json.loads(resp.read().decode('utf-8'))
        return data['choices'][0]['message']['content']
