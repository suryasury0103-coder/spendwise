import os
import secrets
from dotenv import load_dotenv

load_dotenv()


class Config:
    """Application configuration loaded from environment variables."""

    BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    DATABASE_PATH = os.environ.get('DATABASE_PATH', os.path.join(BASE_DIR, 'database.db'))
    DATABASE_URL = os.environ.get('DATABASE_URL', '').strip()

    SECRET_KEY = os.environ.get('SECRET_KEY') or secrets.token_hex(32)
    JWT_SECRET_KEY = os.environ.get('JWT_SECRET_KEY') or SECRET_KEY

    SESSION_LIFETIME_HOURS = int(os.environ.get('SESSION_LIFETIME_HOURS', '24'))
    JWT_LIFETIME_HOURS = int(os.environ.get('JWT_LIFETIME_HOURS', '72'))
    RATE_LIMIT_AUTH_PER_MINUTE = int(os.environ.get('RATE_LIMIT_AUTH_PER_MINUTE', '15'))
    HTTPS_ONLY_COOKIES = os.environ.get('HTTPS_ONLY_COOKIES', '0') == '1'

    CORS_ORIGINS = [
        o.strip() for o in os.environ.get(
            'CORS_ORIGINS',
            'http://localhost:5000,http://127.0.0.1:5000,http://localhost:8081,http://localhost:19006'
        ).split(',') if o.strip()
    ]

    BACKUP_ENCRYPTION_KEY = os.environ.get('BACKUP_ENCRYPTION_KEY', '')

    AI_PROVIDER = os.environ.get('AI_PROVIDER', 'local')
    AI_API_URL = os.environ.get('AI_API_URL', '')
    AI_API_KEY = os.environ.get('AI_API_KEY', '')
    AI_MODEL = os.environ.get('AI_MODEL', '')

    CATEGORIES = [
        'Food', 'Groceries', 'Shopping', 'Transport', 'Education',
        'Entertainment', 'Healthcare', 'Bills', 'Rent', 'Salary',
        'Freelance', 'Investment', 'Other'
    ]
    INCOME_CATEGORIES = {'Salary', 'Freelance', 'Investment', 'Other'}
    PAYMENT_METHODS = ['UPI', 'Card', 'NetBanking', 'Cash', 'Wallet', 'Other']
    SOURCES = ['Manual', 'Notification', 'Import']
