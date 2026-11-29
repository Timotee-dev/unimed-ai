# Getting UNIMED AI onto Google Play

Because the school isn't providing an account, the team publishes under its own organisation. Start the paperwork now: it takes longer than the code.

## Why you need an organisation account

Google requires health and medical apps to be published from an **organisation** developer account, not a personal one. An organisation account needs a **D-U-N-S number** from Dun & Bradstreet. Getting one is free and can take up to 30 days. Google won't create the account without it. If you're offered a D-U-N-S number for a fee, that's a third party: don't pay.

Upside: organisation accounts skip the "12 testers for 14 days" closed-testing rule that new personal accounts face.

## Step by step

| # | Step | Who | Time |
|---|---|---|---|
| 1 | Agree the legal name. "UNIMED" is the university's name, so ask the lecturer whether the business can use it, or register a team name (e.g. "UNIMED AI Health Ventures") and keep "UNIMED AI" as the app title. Run a CAC name search first. | Business team | This week |
| 2 | Register the business name with the Corporate Affairs Commission (CAC) online. This is also strong evidence for the venture creation assessment. | Business team | 1 to 2 weeks |
| 3 | Request a free D-U-N-S number from Dun & Bradstreet using the exact CAC name and address. | Business team | Up to 30 days |
| 4 | Deploy the website (see `DEPLOYMENT.md`) so you have a public URL. Google asks for an organisation website. | Developer | 1 day |
| 5 | Create a Google Play Console organisation account (US$25 one-time fee) with the D-U-N-S number, then verify the contact email and phone. | Group leader | 1 to 3 days |
| 6 | Build the Android app (next phase) and upload it to internal testing. | Developer | |
| 7 | Complete the store listing and policy forms below, then submit for review. | Developer and business team | Review: days |

## Policy forms and what to put in them

* **Privacy policy URL:** `https://YOUR-DOMAIN/privacy/` (already built).
* **Account deletion URL:** `https://YOUR-DOMAIN/delete-account/` (already built). Deletion is also available inside the app under Profile.
* **Health apps declaration:** declare medical features such as symptom checking and health information. Don't declare it as a regulated medical device. The app is a screening and first-aid information tool, says so on every result, and isn't sold as a diagnostic.
* **AI-generated content:** each result has an in-app "Report a problem with this result" button. Google requires this for AI apps.
* **Data safety:** collects name, email, health info (symptoms, health profile). Encrypted in transit and at rest. Users can request deletion. Not shared with third parties, not used for ads.
* **Content rating:** complete the questionnaire. Medical information, no user-to-user chat.
* **Target audience:** 16 and over (the terms already say this).

## Store listing copy (draft)

**Short description (80 characters max):**
Describe symptoms in your own words. Get danger-sign checks and first-aid steps.

**Full description:**
UNIMED AI helps students and staff decide what to do when they feel unwell. Describe your symptoms in plain English or Pidgin, answer a few quick questions, and get a clear urgency level, first-aid steps, what to avoid, and exactly when to get help.

Warning signs such as a stiff neck with fever, unusual bleeding or severe breathing difficulty are checked first, and the app tells you immediately to call the UNIMED Health Line or go to hospital.

Every piece of advice shows its source (WHO, NCDC, IFRC). You can share a screening with a verified health professional for a second opinion. Your data is encrypted and deleted whenever you ask.

UNIMED AI gives preliminary screening and first-aid information. It does not diagnose illness and is not a substitute for a health worker.
