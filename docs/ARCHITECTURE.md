# UNIMED AI architecture

## Overview

```
 Browser (HTML/CSS/JS)          Android app (next phase)
        |  session cookie + CSRF        |  token
        +---------------+---------------+
                        |
                 Django + DRF  (/api/...)
                        |
   +----------+---------+----------+-----------+-----------+
   |          |         |          |           |           |
 accounts   users   screenings  professionals referrals  analytics
                        |
                  ai_engine services
          +-------------+--------------+------------------+
          |             |              |                  |
     extraction     emergency       model            questions
   (TF-IDF, Pidgin) (rules)   (scikit-learn LR)  (information gain)
                        |
                   PostgreSQL
```

The frontend is static files served by WhiteNoise from the same origin as the API, so the web app uses secure, HttpOnly session cookies and no tokens touch JavaScript. AI inference lives in `apps/ai_engine/services/`, separate from request handling in `apps/screenings/services.py`. You can retrain or swap the model without changing application code: each model is a versioned artefact with a SHA-256 integrity check, registered in `AIModelVersion`.

## Data model

| Entity | Purpose | Key relationships |
|---|---|---|
| User | Login identity and role (patient, professional, admin) | 1:1 UserProfile, 1:1 HealthcareProfessional |
| UserProfile | Health profile. Allergies, conditions and medicines are encrypted | User |
| ConsentRecord | Every consent with version, IP, time, withdrawal | User; referenced by Referral |
| Symptom | Catalogue with everyday synonyms and a probe question | M:N Condition through ConditionSymptom |
| Condition | A condition the engine recognises: baseline urgency, duration, prevalence | ConditionSymptom, MedicalGuideline |
| ConditionSymptom | How often a symptom occurs with a condition (0 to 1) | Condition, Symptom |
| FirstAidProtocol | Step-by-step first-aid guide with don'ts, when to get help, linked medicines, source and review status | Linked from RedFlagRule.first_aid and Condition.first_aid |
| MedicalGuideline | Self-care, avoid, when-to-seek-care and education text with sources and review status | Condition (optional) |
| RedFlagRule | Deterministic warning-sign rule with JSON logic, actions, source, review status | |
| AIModelVersion | Trained model artefact, metrics, validation status, active flag | ScreeningSession |
| ScreeningQuestion | Context and symptom probe questions (editable by admins) | Symptom (1:1, optional) |
| ScreeningSession | One screening: duration, severity, temperature, pregnancy, round, pending questions; encrypted description | User, AIModelVersion |
| SessionSymptom | Symptom present or absent, and where it came from (selected, extracted, answered) | ScreeningSession, Symptom |
| ScreeningResponse | Answer to a follow-up question | ScreeningSession, ScreeningQuestion |
| ScreeningResult | Outcome, urgency, explanation, guidance, sources, uncertainty, engine trace | 1:1 ScreeningSession |
| RiskIndicator | Condition match, warning sign or risk factor, with strength | ScreeningResult, Condition, RedFlagRule |
| ResultReport | User flags a result as wrong, unsafe or offensive | ScreeningResult |
| HealthcareProfessional | Profession, regulator, licence, verified flag | User |
| ProfessionalVerification | Application with document, decision and reviewer | HealthcareProfessional |
| Referral | A screening shared with a professional, tied to a consent | ScreeningSession, User, HealthcareProfessional, ConsentRecord |
| ProfessionalReview | Assessment (encrypted), advice to patient, recommendation, agreement with AI | 1:1 Referral |
| Notification | In-app notification | User |
| AuditLog | Append-only security and data-access log | User (nullable) |

## API

All endpoints are under `/api/`. Errors always look like `{"error": {"status", "message", "fields"}}`.

| Method and path | Who | Purpose |
|---|---|---|
| GET `auth/csrf/` | anyone | Set the CSRF cookie |
| POST `auth/register/`, `auth/login/`, `auth/logout/` | | Account and session (`client: "mobile"` on login returns a token) |
| POST `auth/verify-email/`, `auth/verify-email/resend/` | | Email verification |
| POST `auth/password-reset/`, `auth/password-reset/confirm/`, `auth/password-change/` | | Passwords |
| GET, PATCH, DELETE `users/me/` | signed in | Profile and account deletion |
| GET `users/me/consents/`, POST `users/me/consents/{id}/withdraw/` | signed in | Consents |
| GET `symptoms/?q=` | anyone | Symptom catalogue and search |
| POST `symptoms/understand/` | anyone | Recognise symptoms in text |
| GET `health/education/`, `health/conditions/` | anyone | Health tips and supported conditions |
| GET `health/first-aid/`, `health/first-aid/{code}/` | anyone | First-aid library and guides |
| GET `health/config/` | anyone | Emergency line name and number |
| GET, POST `screenings/` | patient | History and start a screening |
| GET, DELETE `screenings/{id}/` | owner | Screening detail, delete |
| POST `screenings/{id}/responses/` | owner | Answer follow-up questions (`finish: true` to stop early) |
| GET `screenings/{id}/result/`, POST `screenings/{id}/result/report/` | owner | Result, report a problem |
| GET, POST `referrals/`, POST `referrals/{id}/cancel/` | patient | Share with a professional |
| POST `professionals/apply/`, GET/PATCH `professionals/me/` | signed in | Professional application |
| GET `professionals/cases/?scope=mine\|pool\|done`, GET `professionals/cases/{id}/` | verified professional | Cases (audited) |
| POST `professionals/cases/{id}/claim/`, `.../review/` | verified professional | Take and review a case |
| GET `notifications/`, POST `notifications/read/`, POST `notifications/contact/` | | Notifications, contact form |
| GET `admin/dashboard/`, `admin/users/`, `admin/verifications/`, `admin/screenings/`, `admin/ai-models/`, `admin/rules/`, `admin/questions/`, `admin/conditions/`, `admin/reports/`, `admin/audit-logs/`, `admin/messages/` | admin | Administration |
| POST `admin/screenings/{id}/access/` | admin | Break-glass access with a reason (audited) |

## Security controls

* **Passwords:** scrypt hashing and Django's password validators.
* **Sessions:** HttpOnly, SameSite=Lax, Secure in production. CSRF is enforced on every session write.
* **Headers:** Content-Security-Policy (`script-src 'self'`, no inline scripts), HSTS, X-Frame-Options DENY, nosniff, Referrer-Policy, Permissions-Policy. API responses are `no-store`.
* **Rate limits:** auth 10 per minute, screenings 30 per hour, contact 5 per hour, anonymous 60 per hour.
* **Encryption at rest:** Fernet (AES + HMAC) on free-text descriptions, profile health fields, patient notes and clinical notes.
* **Least privilege:** admins see screening metadata only. Detail access needs a reason and is logged. Professionals see only cases assigned to them with active consent.
* **Auditing:** sign-ins, failed sign-ins, profile changes, screenings, case views, admin actions. Entries can't be edited or deleted through the application.
* **Frontend:** all dynamic text is inserted with `textContent`, never `innerHTML`.
