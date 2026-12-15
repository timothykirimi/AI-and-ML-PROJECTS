# Hospital Disease Prediction Bot - Django chatbot app + ML model

## Setup
1. Add to settings.py (remove AI_PROVIDER / GROK_* / GEMINI_* - no longer used):
       ML_MODEL_PATH = BASE_DIR / "ml-model" / "trained-models" / "disease_model.joblib"   # optional, this is the default
       ML_SERVICE_URL = ""   # e.g. "http://127.0.0.1:8001/predict" to use the separate Python service
2. Delete the old `ai_service.py` / `grok_service.py` from the app.
3. `python manage.py makemigrations chatbot && python manage.py migrate`
   (models changed: emotion fields removed; Symptom, Disease, Prediction and conversation-state fields added.
   On a database with existing wellness chats, review the migration or start a fresh DB.)
4. Train the model (needs internet for Hugging Face): `cd ml-model && pip install -r requirements.txt && python train.py`
5. Optional separate service: `python ml-model/predict.py --serve --port 8001`
6. In the admin, add Symptoms and Diseases; tick "reviewed" only after checking against credible sources.

## Deploy to Render
1. Push this project to GitHub, making sure the trained model at
   `ml-model/trained-models/disease_model.joblib` is included.
2. In Render, choose **New → Blueprint**, connect the repository, and apply the
   settings in `render.yaml`. The blueprint builds the app, collects static files,
   runs migrations, and starts Gunicorn.
3. After the first deploy, open the service's `onrender.com` URL. Render sets
   `RENDER_EXTERNAL_HOSTNAME` automatically, which is used for Django host and
   CSRF validation.

The SQLite database is excluded from Git and stored on Render's temporary
filesystem, so user and app data may be lost when the service is redeployed or
restarted. Use a persistent database before relying on this deployment for real
users or data.

## Conversation (plan 4.24)
Welcome -> symptoms -> duration / severity / associated symptoms -> confirmation (patient can correct)
-> emergency screening -> prediction request -> results with disclaimer and next steps.
Emergency/self-harm phrases are screened on every message and always override the normal flow.
