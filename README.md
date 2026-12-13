# UNIMED AI

Health screening and first-aid guidance for the University of Medical Sciences, Ondo.
A user describes their symptoms in their own words (English or Pidgin). UNIMED AI checks for danger signs first, asks a few targeted questions, then gives a preliminary screening result, an urgency level and sourced first-aid guidance. A user can share a screening with a verified health professional for review.

Website: https://unimedai.com.ng. The Android app is built from this repository (see below).

GES 311 Venture Creation project by Group 13, Department of Computer Science, 2026/2027 session.

## What's in the box

| Part | Stack |
|---|---|
| Backend | Python, Django, Django REST Framework, PostgreSQL |
| Screening engine | scikit-learn (logistic regression), rule engine, TF-IDF symptom recognition |
| Frontend | HTML5, CSS3, vanilla JavaScript (ES modules), no frameworks |
| Auth | Django sessions for the web, token auth for the Android app |
| Android | Capacitor wrapper around the same frontend, built by GitHub Actions |
| Hosting | Render (web service, Standard plan), Supabase (PostgreSQL), Brevo (email) |

```
unimed_ai/
  backend/
    config/                 settings, urls
    apps/
      accounts/             users, registration, login, email verification, password reset
      users/                health profile, consent records, account deletion
      symptoms/             symptom catalogue and the symptom search / recognition API
      medical_guidelines/   conditions, symptom frequencies, sourced guidance, health tips
      ai_engine/            warning-sign rules, symptom extraction, classifier, question selection
        knowledge/          the clinical knowledge base (JSON) and test vignettes
      screenings/           screening sessions, questions, answers, results, result reports
      professionals/        professional verification, case review
      referrals/            sharing a screening with a professional
      notifications/        in-app notifications, email, contact form
      analytics/            administrator API (dashboard, verification, models, rules, guides, translations, audit)
      care/                 hospitals, clinics and pharmacies for Find care
      surveillance/         campus areas and outbreak watch
      workshops/            paid first-aid workshops: dates, bookings, payments, certificates
      audit/                append-only audit log
      core/                 encryption fields, permissions, security headers, test helpers
  frontend/                 every page and asset, served by Django at the site root
  mobile/                   Android app (Capacitor) and its build scripts
  docs/                     architecture, deployment, Android, Play Store guide, model reports
  render.yaml               Render Blueprint for the live site
```

## Run it locally (Windows)

You need Python 3.12 or newer.

```bat
cd /d C:\Users\HPBV\Desktop\Websites\unimed_ai\backend
python -m pip install -r requirements.txt
copy .env.example .env
python manage.py migrate
python manage.py load_knowledge
python manage.py train_screening_model --activate
python manage.py seed_demo
python manage.py runserver
```

Open http://127.0.0.1:8000.

Without `DATABASE_URL` in `.env`, it uses SQLite, which is fine for development. Set `EMERGENCY_LINE_PHONE` in `.env` to show the UNIMED Health Line number and call buttons. Production uses PostgreSQL (see `docs/DEPLOYMENT.md`).

### Demo accounts (from `seed_demo`)

All use the password `Unimed@2026`. Change or delete them before going live.

| Role | Email |
|---|---|
| Student (patient) | student@unimedai.ng |
| Verified doctor | doctor@unimedai.ng |
| Administrator | admin@unimedai.ng |

### Useful commands

```bat
python manage.py test                                  :: run all the tests
python manage.py import_facilities docs\facilities-template.csv   :: load the places the team has checked
python manage.py send_followup_reminders               :: email check-in reminders (run hourly in production)
python manage.py load_knowledge                        :: reload symptoms, conditions, rules and first-aid guides after editing the JSON files
python manage.py train_screening_model --activate      :: retrain, evaluate, and make the new model live
```

Training writes an evaluation report to `docs/model-reports/`. The latest one is a good slide for the presentation.

## How the screening works

1. **Recognise symptoms** from free text (`"my head dey pain me and my feet swell, no fever"` gives headache and swollen feet, plus "no fever") or from the picker.
2. **Warning-sign rules first.** 36 deterministic rules from WHO ETAT, WHO severe-malaria criteria, NCDC and IFRC first-aid guidance. An emergency rule stops the screening immediately. Rules are independent of the model.
3. **Follow-up questions.** Safety checks linked to the reported symptoms come first, then the questions with the highest expected information gain.
4. **Classifier.** Logistic regression over symptoms (present or explicitly absent), duration and severity, across 26 conditions. Chosen over naive Bayes and random forest by held-out macro F1. Results are shown as strong, possible or less likely, never as a percentage.
5. **Uncertainty.** Too few symptoms, a weak top match, or symptoms no candidate explains all produce an honest "not enough information" result.
6. **First aid first.** Every result leads with what to do right now: step-by-step guides linked to the warning signs and likely condition (35 guides, including CPR, choking, bleeding, seizures, stroke, heart attack, asthma, anaphylaxis, snakebite, burns and sickle cell crisis), relief steps for each reported symptom (50 symptoms), and adult over-the-counter medicine doses. Each medicine is checked against pregnancy, the allergies and long-term conditions in the profile, reported bleeding and suspected conditions, and shown as "don't take this" with the reason when unsafe. The first-aid library is public at `/first-aid/`, so no sign-in is needed in an emergency. After one visit, every guide is saved on the device and works with no internet (see `frontend/sw.js`; bump its `VERSION` when first-aid pages, styles or scripts change).
7. **Urgency and guidance.** Urgency starts from the condition and is raised by severity, unusually long duration, risk factors (pregnancy, SS/SC genotype, long-term condition, age 60+) and urgent warning signs. Guidance comes from the sourced guideline library, never generated text.

## Android app

The `mobile/` folder turns the website into an Android app with Capacitor. GitHub builds it (no Android Studio needed); see [docs/ANDROID.md](docs/ANDROID.md). Each push builds a test APK and, once the upload key is set, the signed release APK. The app talks to the live site at https://unimedai.com.ng and is offered as a free download at https://unimedai.com.ng/download/ (put the signed release APK in `frontend/downloads/unimed-ai.apk`; steps in ANDROID.md).

## Deploying

The live site runs on Render from the `main` branch, using `render.yaml`:

* **Web service:** Render, Standard plan (1 CPU, 2 GB), always on.
* **Database:** Supabase PostgreSQL. Use the **Session pooler** connection string as `DATABASE_URL`; the direct address is IPv6-only and Render can't reach it.
* **Email:** Brevo SMTP for verification and password-reset emails.
* **Domain:** unimedai.com.ng (WhoGoHost), pointed at Render under Settings > Custom Domains.

Every push to `main` redeploys the site. Full steps, environment variables and first-time setup are in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Around the screening

* **SOS** (`/sos/`): one page to call the UNIMED Health Line and send your location to your emergency contact by WhatsApp or SMS. SMS works with no mobile data. A button for it is on every signed-in page.
* **Find care** (`/care/`): hospitals, health centres, clinics and pharmacies, nearest first, with Call and Directions. Only places the team has checked go in; nothing is made up. Fill in `docs/facilities-template.csv` and import it, or add places in the admin page.
* **Follow-up check-in**: 6, 12 or 24 hours after a screening (by urgency), the app asks "How are you feeling now?". "Worse" after an urgent result tells the person to go to hospital now.
* **Outbreak watch** (`/pro/outbreaks/` and the admin page): anonymous counts of screening patterns by campus area (cholera-like diarrhoea, meningitis signs, fever with bleeding, chickenpox, conjunctivitis and more). Crossing a threshold alerts admins and verified professionals. Areas are optional, broad and never shown with names.
* **Medical ID** (`/medical-id/`): blood group, genotype, allergies, conditions, medicines and emergency contact on one card. Saved on the phone only when the person taps Save, so it opens offline.
* **Show this to the nurse** (`/app/screening/summary/`): a one-page, printable summary of the screening and the first aid given.
* **Tap where it hurts**: a body map on the new-screening page that narrows the symptom list to that part of the body.
* **Speak instead of typing**: voice input on the symptom box, using the browser's own speech recognition (Chrome on Android supports it; the button hides where it isn't available).
* **First-aid workshops** (`/workshops/`): students pick a date and book with their name and phone number, then pay in cash at the workshop or by bank transfer. Admins add dates, mark people as paid and attended, and download the list as CSV under Admin > Workshops. Anyone marked attended can print a certificate with their booking reference and phone number.
* **Android download** (`/download/`): the APK with install steps; it says "coming soon" until the file is uploaded.
* **Pidgin and Yoruba guides**: translations are written in the admin page and only shown once a fluent speaker and a clinician have both checked them. Ten Pidgin drafts are included to start from.

First aid, SOS, Medical ID and Find care all work offline after one visit.

## Honest limitations (say these in the presentation)

* The model is trained on **simulated** cases built from published symptom frequencies, because no clinically validated Nigerian symptom dataset is publicly available. It is tested on 42 separately written clinical vignettes (98% top-1, 100% top-3) and 23 emergency vignettes (all correct).
* Every rule, guideline and model version carries a clinical review status, all currently "pending". The next step is sign-off by clinicians at UNIMED, then validation on real, anonymised cases.
* It is not a diagnostic tool and says so on every result.
* Outbreak watch counts screenings, not confirmed cases. It only sees people who use the app.
* Voice input sends audio to the browser maker's speech service (Google, in Chrome). People who'd rather not can type.

## Clinical sign-off

Admin dashboard, then **Warning-sign rules** and **First-aid guides**: a clinician reads each item and you record their name. Approved guides show "Clinically reviewed by ..." to the public, and `load_knowledge` never overwrites approved content.

## Security and privacy

Scrypt password hashing, CSRF protection, a strict Content Security Policy, per-endpoint rate limits, role-based access, Fernet encryption of free-text health data at rest, consent records for every share, licence documents stored privately in the database (checked by file signature, downloadable only by admins, every download audited), break-glass access (with a recorded reason) for admins viewing medical details, an append-only audit log, and full account deletion. Designed against the Nigeria Data Protection Act 2023.

## Team

Group 13, GES 311 Venture Creation, University of Medical Sciences, Ondo.

| Name | Role |
|---|---|
| Arifalo Timothy Moyinoluwa | Group Leader / Lead Developer |
| Olawoye Ayomide Excel | The Business |
| Ogbuagu Kingsley Chibueze | The Business |
| Oke Korede Victor | The Market |
| Imasuen Praise Oyenmwosa | The Market |
| Iluyomade Adewale David | The Future |
| Imasuen Perfect Aiyevbosa | The Future |
| Ogede Enoch Kolade | The Finances |
| Akintunde David Precious | The Finances |
| Olowolayemo Jesupemi Victory | Supporting Documentation |

The website and Android app were designed and built by Arifalo Timothy Moyinoluwa.

## Acknowledgements

We thank our GES 311 lecturers, Dr Babatunde S. Asenuga and Dr. Rachel A. Ololade, for their guidance throughout the course. The name UNIMED AI was his suggestion. The full acknowledgements are on the website at [/acknowledgements/](https://unimedai.com.ng/acknowledgements/).
