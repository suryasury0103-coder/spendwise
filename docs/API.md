# SpendWise REST API Documentation

All `/api/*` endpoints (except `/api/auth/register` and `/api/auth/login`) require authentication via either:
- **Bearer JWT** (`Authorization: Bearer <token>`) for Android/mobile clients, or
- **Flask Session Cookie + `X-CSRF-Token` header** for web browser clients.

## Health Check
- `GET /api/health` — Returns application and database connectivity status (`{"status": "ok", "database": "connected", "backend": "postgresql"|"sqlite"}`) without exposing secrets.

## Authentication
- `POST /api/auth/register` — Register user (`username`, `email`, `password`, `full_name`). Claims legacy records on first user.
- `POST /api/auth/login` — Authenticate and receive JWT + CSRF token.
- `POST /api/auth/logout` — Revoke current session.
- `GET /api/auth/me` — Get authenticated user profile.
- `POST /api/auth/change-password` — Update password (`current_password`, `new_password`).
- `GET /api/auth/sessions` — List active sessions.
- `POST /api/auth/sessions/<id>/revoke` — Revoke a specific session.

## Transactions
- `GET /api/transactions` — List/filter (`q`, `category`, `type`, `payment_method`, `date_from`, `date_to`).
- `POST /api/transactions` — Create transaction (`description`, `amount`, `transaction_type`, `category`, `payment_method`, `merchant`, `notes`, `transaction_date`, `source`).
- `PUT /api/transactions/<id>` — Update owned transaction.
- `DELETE /api/transactions/<id>` — Soft-delete owned transaction.
- `POST /api/transactions/suggest-category` — Suggest category from description/merchant.
- `GET /api/transactions/export/csv` — Download transactions CSV.

## Budgets, Goals & Subscriptions
- `GET /api/budgets` / `POST /api/budgets` — Monthly budget, daily allowance, alerts, and prediction.
- `POST /api/budgets/categories` / `DELETE /api/budgets/categories/<id>` — Category budgets.
- `GET /api/goals` / `POST /api/goals` / `PUT /api/goals/<id>` / `DELETE /api/goals/<id>` — Savings goals.
- `GET /api/subscriptions` / `POST /api/subscriptions` / `PUT /api/subscriptions/<id>` / `DELETE /api/subscriptions/<id>` — Recurring payments.

## Dashboard, Analytics & AI
- `GET /api/dashboard` — KPIs, charts, health score, recent transactions.
- `GET /api/analytics` — Daily, weekly, annual, and month-over-month analytics.
- `GET /api/analytics/export/csv` / `GET /api/analytics/export/pdf` — Export reports.
- `POST /api/ai/ask` — Ask financial question (`question`).

## Mobile Companion & Sync
- `POST /api/mobile/transactions/review` — Submit parsed notification fields for review & duplicate detection.
- `GET /api/mobile/transactions/pending` — List pending reviews.
- `POST /api/mobile/transactions/confirm` — Confirm & save transaction.
- `POST /api/mobile/transactions/reject` — Reject pending notification.
- `GET` / `PUT /api/mobile/status` — Pause/resume monitoring, toggle income tracking, disconnect.
- `POST /api/sync` — Conflict-safe UUID-based bidirectional sync.
- `GET /api/sync/backup` — Download Fernet-encrypted JSON backup.

## Privacy & Settings
- `GET` / `PUT /api/settings` — Currency, AI toggle/provider, cloud sync, biometric preference.
- `GET /api/privacy/export` — Export all user data as JSON.
- `POST /api/privacy/delete-records` — Delete all financial records for the user.
- `POST /api/privacy/delete-account` — Permanently delete account and cascade all records.
