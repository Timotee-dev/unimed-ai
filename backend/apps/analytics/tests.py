import io

from apps.audit.models import AuditLog
from apps.core.testing import EngineTestCase

START = {"symptoms": ["fever", "chills", "headache"], "description": "private details", "duration": "1_3_days", "severity": "moderate"}


class AdminAccessTests(EngineTestCase):
    def setUp(self):
        self.admin_user = self.make_user(email="admin@test.ng", role="admin")
        self.admin = self.client_for(self.admin_user)
        patient = self.client_for(self.make_user())
        res = patient.post("/api/screenings/", START, format="json").json()
        self.sid = patient.post(f"/api/screenings/{res['id']}/responses/", {"finish": True}, format="json").json()["id"]

    def test_non_admins_are_blocked(self):
        patient = self.client_for(self.make_user(email="p2@test.ng"))
        for url in ("/api/admin/dashboard/", "/api/admin/users/", "/api/admin/audit-logs/", "/api/admin/screenings/"):
            self.assertEqual(patient.get(url).status_code, 403, url)

    def test_dashboard(self):
        data = self.admin.get("/api/admin/dashboard/").json()
        self.assertEqual(data["screenings_total"], 1)
        self.assertIsNotNone(data["active_model"])

    def test_screening_list_has_no_medical_details(self):
        row = self.admin.get("/api/admin/screenings/").json()["results"][0]
        self.assertNotIn("reported_symptoms", row)
        self.assertNotIn("description", row)

    def test_break_glass_access_requires_reason_and_is_audited(self):
        self.assertEqual(self.admin.post(f"/api/admin/screenings/{self.sid}/access/", {"reason": "check"}, format="json").status_code, 400)
        res = self.admin.post(f"/api/admin/screenings/{self.sid}/access/", {"reason": "Investigating a reported incorrect result"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertNotIn("description", res.json())
        entry = AuditLog.objects.get(action="admin.screening_accessed")
        self.assertEqual(entry.metadata["reason"], "Investigating a reported incorrect result")

    def test_admin_cannot_change_own_role(self):
        res = self.admin.patch(f"/api/admin/users/{self.admin_user.pk}/", {"is_active": False}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_warning_sign_questions_cannot_be_disabled(self):
        questions = self.admin.get("/api/admin/questions/?purpose=safety").json()
        res = self.admin.patch(f"/api/admin/questions/{questions[0]['id']}/", {"is_active": False}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_audit_log_is_append_only(self):
        entry = AuditLog.objects.first()
        with self.assertRaises(ValueError):
            entry.delete()
        with self.assertRaises(ValueError):
            entry.action = "changed"
            entry.save()


class ClinicalReviewTests(EngineTestCase):
    train_model = False

    def test_first_aid_signoff_requires_clinician_and_shows_publicly(self):
        from apps.medical_guidelines.models import FirstAidProtocol

        admin = self.client_for(self.make_user(email="admin2@test.ng", role="admin"))
        guide = FirstAidProtocol.objects.get(code="cpr")
        url = f"/api/admin/first-aid/{guide.pk}/review/"
        self.assertEqual(admin.post(url, {"review_status": "approved"}, format="json").status_code, 400)
        res = admin.post(url, {"review_status": "approved", "clinician": "Dr A. Bello, Emergency Medicine"}, format="json")
        self.assertEqual(res.status_code, 200)
        public = self.client.get("/api/health/first-aid/cpr/").json()
        self.assertEqual(public["clinician"], "Dr A. Bello, Emergency Medicine")
        self.assertTrue(AuditLog.objects.filter(action="admin.firstaidprotocol_reviewed").exists())
        # Approved content isn't overwritten when the knowledge files are reloaded
        from django.core.management import call_command

        FirstAidProtocol.objects.filter(pk=guide.pk).update(title="Edited after review")
        call_command("load_knowledge", stdout=io.StringIO())
        self.assertEqual(FirstAidProtocol.objects.get(pk=guide.pk).title, "Edited after review")

    def test_rule_signoff(self):
        from apps.ai_engine.models import RedFlagRule

        admin = self.client_for(self.make_user(email="admin3@test.ng", role="admin"))
        rule = RedFlagRule.objects.first()
        res = admin.post(f"/api/admin/rules/{rule.pk}/review/", {"review_status": "approved", "clinician": "Dr B. Okon"}, format="json")
        self.assertEqual(res.json()["clinician"], "Dr B. Okon")
        self.assertEqual(admin.get("/api/admin/dashboard/").json()["rules_pending_review"], RedFlagRule.objects.count() - 1)


class TranslationTests(EngineTestCase):
    train_model = False

    def test_drafts_hidden_until_approved_with_names(self):
        from apps.medical_guidelines.models import FirstAidProtocol, FirstAidTranslation

        self.assertTrue(FirstAidTranslation.objects.filter(language="pcm", protocol__code="cpr", status="draft").exists())
        public = self.client.get("/api/health/first-aid/cpr/?lang=pcm").json()
        self.assertEqual(public["language"], "en")
        self.assertEqual(public["languages"], [])

        admin = self.client_for(self.make_user(email="admin9@test.ng", role="admin"))
        cpr = FirstAidProtocol.objects.get(code="cpr")
        listing = admin.get("/api/admin/translations/?lang=pcm").json()
        draft = next(r for r in listing if r["code"] == "cpr")["translation"]
        payload = {**draft, "status": "approved", "translator": "", "clinician": ""}
        self.assertEqual(admin.put(f"/api/admin/translations/{cpr.pk}/pcm/", payload, format="json").status_code, 400)
        payload.update(translator="Tobi A. (fluent speaker)", clinician="Dr A. Bello")
        self.assertEqual(admin.put(f"/api/admin/translations/{cpr.pk}/pcm/", payload, format="json").status_code, 200)

        public = self.client.get("/api/health/first-aid/cpr/?lang=pcm").json()
        self.assertEqual(public["language"], "pcm")
        self.assertIn("UNIMED Health Line", " ".join(public["steps"]))
        bundle = self.client.get("/api/health/first-aid/?full=1").json()
        self.assertIn("pcm", next(g for g in bundle if g["code"] == "cpr")["translations"])
        # reloading knowledge never overwrites the approved translation
        from django.core.management import call_command

        call_command("load_knowledge", stdout=io.StringIO())
        self.assertEqual(FirstAidTranslation.objects.get(protocol=cpr, language="pcm").status, "approved")
