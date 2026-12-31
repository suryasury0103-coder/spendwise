from datetime import datetime, timedelta

CATEGORY_KEYWORDS = {
    'Food': [
        'swiggy', 'zomato', 'domino', 'pizza', 'burger', 'kfc', 'mcdonald',
        'starbucks', 'cafe', 'coffee', 'restaurant', 'dining', 'bakery', 'biryani',
        'tea', 'chai', 'lunch', 'dinner', 'breakfast', 'eatfit', 'faasos'
    ],
    'Groceries': [
        'bigbasket', 'blinkit', 'zepto', 'instamart', 'dmart', 'reliance fresh',
        'more supermarket', 'grocery', 'groceries', 'vegetables', 'fruits', 'milk',
        'dairy', 'supermarket', 'kirana', 'jiomart'
    ],
    'Shopping': [
        'amazon', 'flipkart', 'myntra', 'ajio', 'nykaa', 'meesho', 'tatacliq',
        'mall', 'clothing', 'shoes', 'electronics', 'croma', 'apple', 'store'
    ],
    'Transport': [
        'uber', 'ola', 'rapido', 'metro', 'irctc', 'railway', 'bus', 'flight',
        'indigo', 'air india', 'petrol', 'diesel', 'fuel', 'hpcl', 'bpcl', 'iocl',
        'parking', 'toll', 'fastag', 'cab', 'auto'
    ],
    'Education': [
        'udemy', 'coursera', 'edx', 'tuition', 'college', 'school', 'university',
        'books', 'stationery', 'exam', 'course', 'byju', 'unacademy', 'library'
    ],
    'Entertainment': [
        'netflix', 'spotify', 'prime video', 'hotstar', 'disney', 'youtube',
        'bookmyshow', 'pvr', 'inox', 'cinema', 'movie', 'game', 'playstation', 'steam'
    ],
    'Healthcare': [
        'apollo', 'pharmeasy', '1mg', 'netmeds', 'pharmacy', 'medical', 'hospital',
        'clinic', 'doctor', 'dentist', 'lab', 'diagnostic', 'medicine', 'health'
    ],
    'Bills': [
        'electricity', 'bescom', 'water', 'gas', 'broadband', 'airtel', 'jio',
        'vi ', 'vodafone', 'recharge', 'dth', 'tata play', 'internet', 'wifi',
        'utility', 'bill', 'postpaid', 'insurance', 'lic'
    ],
    'Rent': [
        'rent', 'landlord', 'housing', 'maintenance', 'society', 'pg ', 'hostel', 'nobroker'
    ],
    'Salary': [
        'salary', 'payroll', 'stipend', 'wages', 'bonus', 'employer'
    ],
    'Freelance': [
        'freelance', 'consulting', 'client payment', 'invoice', 'upwork', 'fiverr'
    ],
    'Investment': [
        'zerodha', 'groww', 'upstox', 'mutual fund', 'sip', 'nps', 'ppf',
        'dividend', 'stocks', 'etf', 'fd ', 'fixed deposit', 'coin'
    ],
}


def suggest_category(description: str = '', merchant: str = '', tx_type: str = 'expense') -> str:
    """Suggest a SpendWise category using merchant name and description keywords."""
    text = f"{merchant or ''} {description or ''}".lower()

    if tx_type == 'income':
        for cat in ('Salary', 'Freelance', 'Investment'):
            if any(kw in text for kw in CATEGORY_KEYWORDS[cat]):
                return cat
        return 'Other'

    for cat, keywords in CATEGORY_KEYWORDS.items():
        if cat in ('Salary', 'Freelance'):
            continue
        if any(kw in text for kw in keywords):
            return cat

    return 'Other'


def detect_duplicate_transaction(conn, user_id: int, amount: float, merchant: str,
                                 transaction_date: str, reference_id: str = '') -> bool:
    """Detect probable duplicate transaction by reference_id or same amount+merchant within 1 day."""
    if reference_id and reference_id.strip():
        ref_match = conn.execute(
            '''SELECT id FROM transactions
               WHERE user_id = ? AND reference_id = ? AND is_deleted = 0''',
            (user_id, reference_id.strip())
        ).fetchone()
        if ref_match:
            return True

    try:
        dt = datetime.strptime(transaction_date[:10], '%Y-%m-%d')
        d_min = (dt - timedelta(days=1)).strftime('%Y-%m-%d')
        d_max = (dt + timedelta(days=1)).strftime('%Y-%m-%d')
    except ValueError:
        d_min = d_max = transaction_date[:10]

    merchant_norm = (merchant or '').strip().lower()
    rows = conn.execute(
        '''SELECT merchant, description FROM transactions
           WHERE user_id = ? AND ABS(amount - ?) < 0.01
             AND transaction_date BETWEEN ? AND ? AND is_deleted = 0''',
        (user_id, float(amount), d_min, d_max)
    ).fetchall()

    for r in rows:
        existing_m = (r['merchant'] or r['description'] or '').strip().lower()
        if not merchant_norm or merchant_norm in existing_m or existing_m in merchant_norm:
            return True

    return False
