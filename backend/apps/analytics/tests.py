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
