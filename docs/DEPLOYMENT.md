# Deploying UNIMED AI (Render + PostgreSQL)

## 1. Create the database

In Render, create a **PostgreSQL** instance and copy its *Internal Database URL*.

## 2. Create the web service

* **Root directory:** `backend`
* **Build command:**
  ```
  pip install -r requirements.txt && python manage.py collectstatic --noinput
  ```
* **Start command:**
  ```
  python manage.py migrate && python manage.py load_knowledge && python manage.py train_screening_model --activate && gunicorn config.wsgi --bind 0.0.0.0:$PORT --workers 2
  ```
  Training takes a few seconds and is seeded, so every deploy produces the same model. It runs at start-up because Render's disk isn't persistent between deploys.

## 3. Environment variables

| Name | Value |
|---|---|
| `DEBUG` | `false` |
| `SECRET_KEY` | a long random string |
| `FIELD_ENCRYPTION_KEY` | output of `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. **Back it up.** Losing it makes encrypted health data unreadable. |
| `DATABASE_URL` | the Render internal database URL |
| `ALLOWED_HOSTS` | `your-app.onrender.com` (plus your own domain) |
| `CSRF_TRUSTED_ORIGINS` | `https://your-app.onrender.com` |
| `SITE_URL` | `https://your-app.onrender.com` |
| `EMAIL_BACKEND` and the SMTP settings | so verification and reset emails send for real |

## 4. First-time setup

From the Render shell:

```
python manage.py createsuperuser
```

The superuser gets the admin role and can sign in at `/admin/` (the platform dashboard) or `/django-admin/` (Django's built-in admin). Don't run `seed_demo` in production, or delete the demo accounts afterwards.

## 5. Before real users

* Have a UNIMED clinician review the warning-sign rules (Admin, then Warning-sign rules) and the guidance text, and record each sign-off.
* Replace the demo accounts.
* Check `python manage.py check --deploy` shows no warnings.
