# SpendWise Security & Privacy Architecture

## 1. Authentication & Authorization
- **Password Hashing:** Argon2id via `argon2-cffi` (`time_cost=2, memory_cost=65536, parallelism=2`).
- **Session & Token Management:** Signed HS256 JWTs backed by a `sessions` table (`token_id` / `jti` revocation check on every request).
- **User Isolation:** Every query scopes by `user_id` resolved strictly from the verified JWT or server-side Flask session—never from client-supplied IDs.
- **Rate Limiting:** Sliding-window rate limiting on `/api/auth/register` and `/api/auth/login`.
- **CSRF & Cookie Security:** `HttpOnly`, `SameSite=Lax` cookies (`Secure` when `HTTPS_ONLY_COOKIES=1`), plus `X-CSRF-Token` validation for cookie-authenticated mutations.

## 2. Android Companion Privacy
- Uses Android's official `NotificationListenerService` with explicit pre-permission disclosure.
- Never accesses private Google Pay / PhonePe databases.
- Ignores OTPs, failed payments, promos, balance alerts, and incoming credits (unless opted in).
- Never collects UPI PIN, OTP, CVV, or bank passwords, and discards raw notification text immediately after local parsing.
- Stores JWT tokens in `EncryptedSharedPreferences` (AES-256-GCM / AES-256-SIV) and supports `BiometricPrompt` app lock.

## 3. Storage, Supabase RLS & Encryption Honesty
- Local development SQLite (`database.db`) is **not** encrypted at rest by default.
- Production Supabase PostgreSQL uses SSL (`sslmode=require`) and Row Level Security (`ENABLE ROW LEVEL SECURITY` on all 12 tables with `app.current_user_id` isolation policies in `database/postgres_schema.sql`).
- Keep `DATABASE_URL`, `SECRET_KEY`, and `JWT_SECRET_KEY` strictly on the Render backend; never expose them in Expo, Vercel, or GitHub.
- For encrypted portability, `/api/sync/backup` produces a Fernet-encrypted (`AES-128-CBC + HMAC-SHA256`) payload using `BACKUP_ENCRYPTION_KEY` or a user-supplied passphrase.
- Production deployments must run behind HTTPS with `HTTPS_ONLY_COOKIES=1` and strong random `SECRET_KEY` / `JWT_SECRET_KEY` values.
