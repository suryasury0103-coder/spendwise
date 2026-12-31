# SpendWise — Privacy-First AI Personal Finance Management System

SpendWise upgrades the original Smart Expense Tracker into a full-stack personal finance platform with a modular Flask REST API, dark-theme fintech web dashboard, local AI financial assistant, and a Kotlin Android companion app using `NotificationListenerService`.

## Features
- **Financial Dashboard:** Income, expenses, balance, monthly savings, budget progress, Chart.js visualizations, and a transparent rule-based Financial Health Score (0–100).
- **Transaction Management:** Add, edit, delete, search, filter (category, date, payment method), auto-category suggestions, and CSV export.
- **Smart Budgets:** Monthly overall budget, category budgets, daily spending allowance, 50%/80%/100% alerts, and predictive burn-rate monitoring.
- **Savings Goals & Subscriptions:** Goal progress with recommended monthly savings; recurring payment tracking with 7-day reminders.
- **Analytics & Reports:** Daily, weekly, monthly, and annual breakdowns with CSV and PDF report downloads.
- **AI Financial Assistant:** Queries only the authenticated user's SQLite records using exact SQL calculations and clearly separates facts from projections. Supports local deterministic mode or an optional OpenAI-compatible provider.
- **Android Companion (`android_companion/`):** Uses Android's official `NotificationListenerService` for Google Pay, PhonePe, Paytm, BHIM UPI, and Amazon Pay with local parsing, duplicate detection, review/confirm UI, `EncryptedSharedPreferences`, BiometricPrompt lock, and WorkManager offline sync.

## Installation & Running

1. **Install Python dependencies:**
   ```bash
   pip install -r requirements.txt
   ```
2. **Configure environment (optional for local dev):**
   Copy `.env.example` to `.env` and set `SECRET_KEY` and `JWT_SECRET_KEY`.
3. **Run the Flask server:**
   ```bash
   python app.py
   ```
   Open `http://127.0.0.1:5000` in your browser.
4. **Legacy Data Migration:**
   Existing `database.db` records from Smart Expense Tracker (`transactions` and `budget` tables) are preserved and automatically attached to the first registered account.

## Running Tests

- **Backend & Migration Tests:**
  ```bash
  python -m pytest -v
  ```
- **Android Companion App:**
  Open `android_companion/` in Android Studio (JDK 17, Android SDK 35) and run `./gradlew test` or deploy to an emulator/device. For Android emulator, use backend URL `http://10.0.2.2:5000`.

## Production Hosting (Supabase + Render + Vercel)
- **Supabase (PostgreSQL):**
  1. Create a Supabase project and copy the PostgreSQL connection string (`DATABASE_URL`).
  2. Apply `database/postgres_schema.sql` (or run `python scripts/migrate_sqlite_to_postgres.py --sqlite database.db` with `DATABASE_URL` set to migrate existing SQLite data safely).
- **Render (Flask + Gunicorn):**
  1. Connect your GitHub repository; Render reads `render.yaml` (`gunicorn app:app --bind 0.0.0.0:$PORT`, health check `/api/health`).
  2. Set `DATABASE_URL` and `CORS_ORIGINS` in Render's Environment dashboard.
- **Vercel (Expo Web Frontend):**
  1. Connect the same GitHub repository; Vercel reads `vercel.json` (`cd mobile_app && npx expo export --platform web`).
  2. Set `EXPO_PUBLIC_API_URL` to your Render backend URL.
- **Android Development Build (`mobile_app/`):**
  ```bash
  cd mobile_app
  npm install
  npx expo prebuild --platform android
  npx expo run:android
  ```
