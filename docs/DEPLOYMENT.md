# Deploying UNIMED AI (Render + PostgreSQL)

## Quick way: the Blueprint

1. Make a Fernet key on your computer and save a copy somewhere safe (losing it makes saved health details unreadable):
   ```
   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```
2. In Supabase, create a project (Pro plan). Open **Connect**, choose **Session pooler**, and copy the connection string with your database password filled in. Use the pooler: the direct address is IPv6-only and Render can't reach it.
3. In Render, choose **New > Blueprint**, connect GitHub and pick `Timotee-dev/unimed-ai` (branch `main`). Render reads `render.yaml` and creates the website on the Standard plan.
4. When it asks, paste `DATABASE_URL` (the Supabase string), `FIELD_ENCRYPTION_KEY` (the key) and your Brevo SMTP login and key as `EMAIL_HOST_USER` and `EMAIL_HOST_PASSWORD`. Leave `EMERGENCY_LINE_PHONE` empty until the school confirms the number.
5. Wait for the first deploy (about 5 minutes). It works straight away at the `onrender.com` address Render shows.
6. Domain: in the service's **Settings > Custom Domains**, add `unimedai.com.ng` and `www.unimedai.com.ng`. In WhoGoHost's DNS, add the A record and the CNAME record Render shows, then wait for Render to mark both as verified.
7. Do the first-time setup in section 4 below.

`ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` and `SITE_URL` are set for unimedai.com.ng in `render.yaml`; the onrender.com address is added automatically.

## By hand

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
| `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `SITE_URL` | not needed for the `.onrender.com` address (Render tells the app its own address). Set them only for your own domain. |
| `EMAIL_BACKEND` and the SMTP settings | so verification and reset emails send for real |
| `CORS_ALLOWED_ORIGINS` | leave unset (defaults to `https://localhost`, where the Android app's pages live). Only change it if you know why. |

Name the web service `unimed-ai` so its address is `https://unimed-ai.onrender.com`, the address the Android app uses by default. If Render gives you a different address, set the `UNIMED_API_URL` variable on GitHub (see [ANDROID.md](ANDROID.md)) and rebuild the app.

## Free plan limits to plan around

* **A Free web service sleeps after 15 minutes without visitors** and takes about a minute to wake. The app and website show "Connecting to UNIMED AI…" while it wakes. Open the site a few minutes before a demo or presentation.
* **A Free Postgres database expires 30 days after it's created** and is deleted 14 days after that unless it's upgraded. Before the presentation, either upgrade the database to a paid plan or create the Free database no more than a few weeks before you need it.

## 4. First-time setup

From the Render shell:

```
python manage.py createsuperuser
```

The superuser gets the admin role and can sign in at `/admin/` (the platform dashboard) or `/django-admin/` (Django's built-in admin). Don't run `seed_demo` in production, or delete the demo accounts afterwards.

Then load the places the team has checked, and rename the starting campus areas (Admin, then Outbreak watch) to real hostel names:

```
python manage.py import_facilities docs/facilities-template.csv
```

## Follow-up reminders

Create a Render **Cron Job** from the same repository, schedule `0 * * * *`, command `cd backend && python manage.py send_followup_reminders`, with the same environment variables as the web service. It emails people whose check-in is due. Without it, check-ins still appear in the app; only the email is skipped.

## Notes

* Licence documents from professional applications are stored in PostgreSQL, not on disk, so they survive redeploys. No Cloudinary account is needed.
* Rate limits are per IP address for signed-out visitors, and a whole campus can share one address. Defaults are generous (`THROTTLE_ANON=1000/hour`, `THROTTLE_PUBLIC_READ=10000/hour`, `THROTTLE_AUTH=30/minute`). Adjust them with environment variables if needed.
* The site asks the browser for location (SOS, Find care) and the microphone (voice input). Both need HTTPS, which Render provides.
* After changing first-aid, SOS, Medical ID or Find care pages, styles or scripts, bump `VERSION` in `frontend/sw.js` so phones pick up the new offline copy.

## 5. Before real users

* Have a UNIMED clinician review the warning-sign rules (Admin, then Warning-sign rules) and the guidance text, and record each sign-off.
* Have a fluent speaker and a clinician check each Pidgin and Yoruba translation before approving it (Admin, then Translations).
* Replace the demo accounts.
* Check `python manage.py check --deploy` shows no warnings.
