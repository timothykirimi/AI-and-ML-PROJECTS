# Smart Expense Tracker — Maseno University (CIT 309)

Flutter (Android/iOS) + FastAPI + PostgreSQL, JWT auth, bcrypt hashing.

## Features mapped to the proposal
| Proposal item | Where |
|---|---|
| JWT auth, bcrypt | `backend/app/security.py`, `routers/auth.py` |
| Expense entry + custom categories | `routers/expenses.py`, `routers/categories.py` |
| Automated categorization | `app/categorizer.py` (keyword scoring) |
| Simulated M-Pesa integration | `categorizer.parse_mpesa_sms` -> `POST /expenses/parse-sms` |
| Monthly budgets + 80% / 100% alerts | `routers/budgets.py`, `services.py` |
| Pie + bar charts | `mobile/lib/screens/dashboard_tab.dart`, `reports_tab.dart` (fl_chart) |
| PDF reports | `GET /reports/export/pdf` (reportlab) |
| 3NF ERD (Users, Categories, Expenses, Budgets) | `backend/app/models.py` |
| Unit/integration tests | `backend/tests/test_api.py` |

## 1. Run the backend
```bash
docker compose up -d db                 # PostgreSQL 15
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                    # Windows: copy .env.example .env
uvicorn app.main:app --reload --host 0.0.0.0
```
Open http://localhost:8000/docs for the interactive API (use "Authorize" with the token from `/auth/login`).
Or run everything in Docker: `docker compose up --build`.
For M-Pesa cancellation and insufficient-balance results, set `MPESA_CALLBACK_URL`
to a publicly reachable HTTPS URL ending in `/payments/mpesa/callback` (for local
development, use a tunnel) so Safaricom can send the transaction result back.

Tests (no Postgres needed): `cd backend && pytest -q`

## 2. Run the mobile app
```bash
cd mobile
flutter create --org ke.ac.maseno --project-name smart_expense_tracker .   # generates android/ios folders, keeps lib/
flutter pub get
flutter run                              # emulator: API at http://10.0.2.2:8000
# real phone on same Wi-Fi:
flutter run --dart-define=API_URL=http://<YOUR-PC-IP>:8000
```
Android dev only: in `android/app/src/main/AndroidManifest.xml` add
`android:usesCleartextTraffic="true"` to `<application>` (plain HTTP in development).
Use HTTPS in production, as stated in the proposal's ethical considerations.

## 3. Deploy the API and build platform apps

Render hosts the FastAPI backend and the Flutter static web app. The
`render.yaml` Blueprint creates both services. In Render, choose **New →
Blueprint**, connect this repository, and set Blueprint Path to
`smart-expense-tracker/render.yaml`. Its service `rootDir` is relative to the
repository root. Provide `DATABASE_URL` when prompted. Create a Render
PostgreSQL database and use its **internal database URL** for this value; do
not rely on the local SQLite database for a deployed service. Render generates
`SECRET_KEY`. Sync the Blueprint in Render to create or update both services.
The static site builds with Flutter 3.44.4 and uses the configured API URL.

After deployment, check `https://<your-api-service>.onrender.com/health`.
Add payment credentials as Render environment variables if needed. Set
`MPESA_CALLBACK_URL` to
`https://<your-api-service>.onrender.com/payments/mpesa/callback`.
Never commit `.env` files or put payment secrets in the Flutter app.

Build each client with the deployed API URL (replace the example URL):

```powershell
cd mobile
flutter pub get
flutter build web --release --dart-define=API_URL=https://<your-api-service>.onrender.com
flutter build apk --release --dart-define=API_URL=https://<your-api-service>.onrender.com
flutter build windows --release --dart-define=API_URL=https://<your-api-service>.onrender.com
flutter build ios --release --dart-define=API_URL=https://<your-api-service>.onrender.com
flutter build macos --release --dart-define=API_URL=https://<your-api-service>.onrender.com
```

The Android APK is written to
`mobile/build/app/outputs/flutter-apk/app-release.apk`. The current Android
release configuration uses a debug signing key, so this APK is for testing and
not Google Play distribution.

Windows builds require Visual Studio with the Desktop development with C++
workload. iOS and macOS builds require macOS and Xcode. For App Store or Play
Store distribution, configure the platform bundle/application IDs and release
signing; the Android project currently uses a debug signing key.

## API summary
`POST /auth/register|login` · `GET /auth/me` · `GET/POST/PUT/DELETE /categories`
`GET/POST/PUT/DELETE /expenses` · `POST /expenses/parse-sms` · `GET /expenses/suggest-category`
`GET/PUT/DELETE /budgets` · `GET /reports/summary|trend|export/pdf`

Sample M-Pesa SMS to try:
`QJ12ABC345 Confirmed. Ksh250.00 paid to NAIVAS SUPERMARKET. on 3/12/26 at 2:15 PM. New M-PESA balance is Ksh1,200.00.`
