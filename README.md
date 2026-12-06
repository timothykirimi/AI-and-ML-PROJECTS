# 🌿 Serenity — AI-Powered Mental Health Support System

A production-structured Django web application providing compassionate AI-powered mental wellness support, mood tracking, journaling, and personalised recommendations.

> **Important:** Serenity is a wellness support tool. It is **not** a replacement for professional mental health care, therapy, or medical advice. If you or someone you know is in crisis, please contact emergency services or a crisis helpline immediately.

---

## Features

| Module | Description |
|---|---|
| 🤖 **AI Chat** | Real-time emotional support powered by Grok AI with crisis detection |
| 😊 **Mood Tracking** | Daily check-ins with emotion tags, notes, and streak tracking |
| 📓 **Journal** | Private journal entries with mood tagging |
| ⭐ **Recommendations** | AI-generated personalised wellness tips |
| 📊 **Analytics** | Charts and insights via Chart.js |
| 📚 **Resources** | Wellness articles, coping guides, emergency help |
| 🛡️ **Safety System** | Crisis detection, emergency guidance, admin review panel |
| 🔔 **Feedback** | Session ratings and AI response flagging |
| 👤 **Profiles** | Support goals, emergency contacts, notification preferences |

---

## Tech Stack

- **Backend:** Django 4.2
- **Frontend:** Bootstrap 5, Chart.js, vanilla JS
- **Database:** SQLite (dev) / PostgreSQL (production)
- **AI:** Grok API (x.ai) via environment variable
- **Fonts:** Playfair Display + DM Sans (Google Fonts)
- **Static serving:** WhiteNoise

---

## Quick Start

### 1. Clone / extract the project

```bash
cd serenity_mental_health
```

### 2. Create and activate a virtual environment

```bash
python -m venv venv
source venv/bin/activate        # Linux / macOS
venv\Scripts\activate           # Windows
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

```bash
cp .env.example .env
```

Edit `.env` and set at minimum:

```env
SECRET_KEY=your-long-random-secret-key
DEBUG=True
AI_PROVIDER=groq
GROQ_API_KEY=your-groq-api-key-here
```

The app supports `groq`, `grok`, or `gemini` through `AI_PROVIDER`. For Grok, set `AI_PROVIDER=grok` and provide `GROK_API_KEY`; for Gemini, set `AI_PROVIDER=gemini` and provide `GEMINI_API_KEY`. Chat and recommendation generation use the same provider setting.

### 5. Run migrations

```bash
python manage.py migrate
```

### 6. Seed sample data (recommended for first run)

```bash
python manage.py seed_data
```

This creates:
- **Admin user:** `admin` / `admin123`
- **Demo user:** `demo` / `demo1234`
- Sample mood entries, recommendations, and wellness resources

### 7. Start the development server

```bash
python manage.py runserver
```

Visit **http://127.0.0.1:8000**

---

## Project Structure

```
serenity_mental_health/
├── mental_health_support/      # Django project settings & root URLs
│   ├── settings.py
│   ├── urls.py
│   └── wsgi.py
│
├── users/                      # Auth, profiles, support goals
├── chatbot/                    # AI chat sessions, Grok integration
│   └── grok_service.py         # ← All Grok API calls live here
├── mood/                       # Daily mood check-ins, history
├── journal/                    # Private journal entries
├── recommendations/            # AI-generated wellness tips
├── resources/                  # Wellness articles, emergency help
├── dashboard/                  # Landing page, home dashboard, analytics
│   └── management/commands/
│       └── seed_data.py        # Development seed command
├── safety/                     # CrisisFlag model, admin review
├── feedback/                   # Session ratings, flagged responses
│
├── templates/                  # All HTML templates
│   ├── base.html               # Sidebar layout, toasts, navigation
│   ├── dashboard/
│   ├── chatbot/
│   ├── mood/
│   ├── journal/
│   ├── recommendations/
│   ├── resources/
│   ├── users/
│   ├── safety/
│   └── feedback/
│
├── static/
│   ├── css/app.css
│   └── js/app.js
│
├── tests/
│   ├── test_models.py          # Model unit tests
│   ├── test_views.py           # View / auth integration tests
│   └── test_grok_service.py    # AI service & crisis detection tests
│
├── .env.example
├── requirements.txt
└── manage.py
```

---

## Running Tests

```bash
python manage.py test tests
```

Or run individual test modules:

```bash
python manage.py test tests.test_models
python manage.py test tests.test_views
python manage.py test tests.test_grok_service
```

---

## Grok AI Integration

All AI calls are centralised in `chatbot/grok_service.py`. Three separate prompt types:

| Function | Purpose |
|---|---|
| `get_support_response()` | Empathetic chat responses with full conversation context |
| `classify_emotion()` | Detects dominant emotion from user message (returns JSON) |
| `generate_recommendations()` | Creates 3 personalised wellness tips based on mood data |

**Set one provider and its matching key in `.env`:**

```env
AI_PROVIDER=groq
GROQ_API_KEY=...
# Or: AI_PROVIDER=grok with GROK_API_KEY=...
# Or: AI_PROVIDER=gemini with GEMINI_API_KEY=...
```

**Fallback behaviour:** If the API key is missing or the API is unavailable, all functions return safe fallback responses — the app never crashes or shows raw errors to users.

---

## Safety & Crisis System

Crisis detection operates in **two layers**:

1. **Local keyword scan** (`detect_crisis_locally()`) — instant, no API call required. Scans for ~20 crisis terms.
2. **Grok classification** — the emotion classifier also returns a `crisis_detected` boolean.

When crisis language is detected:
- An **emergency alert banner** is shown immediately in the chat UI
- A `CrisisFlag` record is created in the database (stores only a 200-char excerpt, not full content)
- The session is marked `flagged_crisis = True`
- Staff can review flags at `/safety/crisis-flags/`

**Emergency resources shown to users:**
- US: 988 Suicide & Crisis Lifeline
- Crisis Text Line: Text HOME to 741741
- Always: call local emergency services

---

## Admin Panel

Access at `/admin/` with staff credentials.

Key admin views:
- **ChatSession** — view flagged conversations (non-superusers only see flagged sessions)
- **CrisisFlag** — privacy-aware crisis review with severity levels
- **WellnessResource** — manage articles and emergency content
- **Feedback** — view flagged AI responses
- **UserProfile** — manage user accounts

---

## Production Deployment Checklist

- [ ] Set `DEBUG=False` in `.env`
- [ ] Set a strong, unique `SECRET_KEY`
- [ ] Set `ALLOWED_HOSTS` to your domain
- [ ] Configure `DATABASE_URL` for PostgreSQL
- [ ] Run `python manage.py collectstatic`
- [ ] Set up HTTPS (required for `SESSION_COOKIE_SECURE=True`)
- [ ] Configure email backend for password resets
- [ ] Set `CRISIS_EMAIL_ALERT` for admin notifications
- [ ] Use a process manager (gunicorn + nginx recommended)

---

## Key URLs

| URL | Description |
|---|---|
| `/` | Landing page |
| `/dashboard/` | User dashboard |
| `/chatbot/` | Chat session list |
| `/chatbot/new/` | Start new chat |
| `/mood/` | Daily mood check-in |
| `/mood/history/` | Mood history & charts |
| `/journal/` | Journal entries |
| `/recommendations/` | Wellness recommendations |
| `/recommendations/generate/` | Generate new AI recommendations |
| `/dashboard/analytics/` | Analytics & insights |
| `/resources/` | Wellness resource centre |
| `/feedback/` | Submit feedback |
| `/safety/crisis-flags/` | Crisis flags (staff only) |
| `/admin/` | Django admin panel |
| `/users/register/` | Registration |
| `/users/login/` | Login |
| `/users/profile/` | User profile |

---

## Disclaimer

Serenity is provided as a wellness support tool for informational and emotional support purposes only. It is **not** a licensed mental health service, does not provide medical advice, and is not a substitute for professional care. Always seek the guidance of qualified health professionals for any mental health concerns.
