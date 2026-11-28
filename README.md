# UNIMED AI

Health screening and first-aid guidance for the University of Medical Sciences, Ondo.
A user describes their symptoms in their own words (English or Pidgin). UNIMED AI checks for danger signs first, asks a few targeted questions, then gives a preliminary screening result, an urgency level and sourced first-aid guidance. A user can share a screening with a verified health professional for review.

GS Venture Creation project, 2026/2027 session.

## What's in the box

| Part | Stack |
|---|---|
| Backend | Python, Django, Django REST Framework, PostgreSQL |
| Screening engine | scikit-learn (logistic regression), rule engine, TF-IDF symptom recognition |
| Frontend | HTML5, CSS3, vanilla JavaScript (ES modules), no frameworks |
| Auth | Django sessions for the web, token auth for the coming Android app |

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
      analytics/            administrator API (dashboard, verification, models, rules, audit)
      audit/                append-only audit log
      core/                 encryption fields, permissions, security headers, test helpers
  frontend/                 every page and asset, served by Django at the site root
  docs/                     architecture, deployment, Play Store guide, model reports
```

## Run it locally (Windows)

You need Python 3.12 or newer.

```bat
cd /d C:\Users\HPBV\Desktop\unimed_ai\backend
python -m pip install -r requirements.txt
copy .env.example .env
python manage.py migrate
python manage.py load_knowledge
python manage.py train_screening_model --activate
python manage.py seed_demo
python manage.py runserver
```

Open http://127.0.0.1:8000.

Without `DATABASE_URL` in `.env`, it uses SQLite, which is fine for development. Production uses PostgreSQL (see `docs/DEPLOYMENT.md`).

### Demo accounts (from `seed_demo`)

All use the password `Unimed@2026`. Change or delete them before going live.

| Role | Email |
|---|---|
| Student (patient) | student@unimedai.ng |
| Verified doctor | doctor@unimedai.ng |
| Administrator | admin@unimedai.ng |

### Useful commands

```bat
python manage.py test                                  :: run all 49 tests
python manage.py load_knowledge                        :: reload symptoms, conditions, rules after editing the JSON files
python manage.py train_screening_model --activate      :: retrain, evaluate, and make the new model live
```

Training writes an evaluation report to `docs/model-reports/`. The latest one is a good slide for the presentation.

## How the screening works

1. **Recognise symptoms** from free text (`"my head dey pain me and my feet swell, no fever"` gives headache and swollen feet, plus "no fever") or from the picker.
2. **Warning-sign rules first.** 36 deterministic rules from WHO ETAT, WHO severe-malaria criteria, NCDC and IFRC first-aid guidance. An emergency rule stops the screening immediately. Rules are independent of the model.
3. **Follow-up questions.** Safety checks linked to the reported symptoms come first, then the questions with the highest expected information gain.
4. **Classifier.** Logistic regression over symptoms (present or explicitly absent), duration and severity, across 26 conditions. Chosen over naive Bayes and random forest by held-out macro F1. Results are shown as strong, possible or less likely, never as a percentage.
5. **Uncertainty.** Too few symptoms, a weak top match, or symptoms no candidate explains all produce an honest "not enough information" result.
6. **Urgency and guidance.** Urgency starts from the condition and is raised by severity, unusually long duration, risk factors (pregnancy, SS/SC genotype, long-term condition, age 60+) and urgent warning signs. Guidance comes from the sourced guideline library, never generated text.

## Honest limitations (say these in the presentation)

* The model is trained on **simulated** cases built from published symptom frequencies, because no clinically validated Nigerian symptom dataset is publicly available. It is tested on 42 separately written clinical vignettes (98% top-1, 100% top-3) and 23 emergency vignettes (all correct).
* Every rule, guideline and model version carries a clinical review status, all currently "pending". The next step is sign-off by clinicians at UNIMED, then validation on real, anonymised cases.
* It is not a diagnostic tool and says so on every result.

## Security and privacy

Scrypt password hashing, CSRF protection, a strict Content Security Policy, per-endpoint rate limits, role-based access, Fernet encryption of free-text health data at rest, consent records for every share, break-glass access (with a recorded reason) for admins viewing medical details, an append-only audit log, and full account deletion. Designed against the Nigeria Data Protection Act 2023.
