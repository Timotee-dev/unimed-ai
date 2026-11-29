from django.db import connection
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.core.testing import EngineTestCase
from apps.screenings.models import ResultReport, ScreeningSession

START = {"symptoms": ["fever", "chills", "headache"], "duration": "1_3_days", "severity": "moderate"}


class ScreeningFlowTests(EngineTestCase):
    def setUp(self):
        self.user = self.make_user()
        self.api = self.client_for(self.user)

    def complete(self, data=START, yes=()):
        res = self.api.post("/api/screenings/", data, format="json")
        self.assertEqual(res.status_code, 201, res.content)
        body = res.json()
        while body["status"] == "awaiting_answers":
            answers = [{"symptom": q["symptom"], "answer": "yes" if q["symptom"] in yes else "no"} for q in body["questions"]]
            body = self.api.post(f"/api/screenings/{body['id']}/responses/", {"answers": answers}, format="json").json()
        return body

    def test_full_flow_produces_structured_result(self):
        body = self.complete()
        self.assertEqual(body["status"], "completed")
        result = body["result"]
        for key in ("ai_findings", "warning_signs", "clinical_guidance", "disclaimer", "model", "urgency"):
            self.assertIn(key, result)
        self.assertEqual(result["ai_findings"][0]["condition"], "malaria")
        # Model confidence must never be exposed as a number
        self.assertNotIn("score", result["ai_findings"][0])
        self.assertFalse(result["model"]["clinically_validated"])
        self.assertTrue(AuditLog.objects.filter(action="screening.completed").exists())

    def test_free_text_only(self):
        body = self.complete({"description": "my head dey pain me and my feet is swollen", "duration": "1_3_days", "severity": "mild"})
        names = [s["code"] for s in body["reported_symptoms"] if s["present"]]
        self.assertIn("headache", names)
        self.assertIn("leg_swelling", names)
        self.assertEqual(body["status"], "completed")

    def test_emergency_stops_screening_immediately(self):
        res = self.api.post("/api/screenings/", {"symptoms": ["fever", "stiff_neck"], "duration": "less_than_day", "severity": "severe"}, format="json")
        body = res.json()
        self.assertEqual(body["status"], "emergency")
        self.assertEqual(body["questions"], [])
        self.assertEqual(body["result"]["urgency"], "emergency")

    def test_emergency_from_follow_up_answer(self):
        res = self.api.post("/api/screenings/", START, format="json").json()
        answers = [{"symptom": q["symptom"], "answer": "yes" if q["symptom"] == "unusual_bleeding" else "no"} for q in res["questions"]]
        self.assertIn("unusual_bleeding", [q["symptom"] for q in res["questions"]])
        body = self.api.post(f"/api/screenings/{res['id']}/responses/", {"answers": answers}, format="json").json()
        self.assertEqual(body["status"], "emergency")
        self.assertEqual(body["result"]["headline"], "Fever with unusual bleeding")

    def test_finish_early(self):
        res = self.api.post("/api/screenings/", START, format="json").json()
        body = self.api.post(f"/api/screenings/{res['id']}/responses/", {"answers": [], "finish": True}, format="json").json()
        self.assertEqual(body["status"], "completed")

    def test_rejects_answers_to_questions_not_asked(self):
        res = self.api.post("/api/screenings/", START, format="json").json()
        bad = self.api.post(f"/api/screenings/{res['id']}/responses/", {"answers": [{"symptom": "rash", "answer": "yes"}]}, format="json")
        self.assertEqual(bad.status_code, 400)

    def test_validation(self):
        self.assertEqual(self.api.post("/api/screenings/", {"duration": "1_3_days", "severity": "mild"}, format="json").status_code, 400)
        self.assertEqual(self.api.post("/api/screenings/", {**START, "symptoms": ["made_up"]}, format="json").status_code, 400)
        self.assertEqual(self.api.post("/api/screenings/", {**START, "severity": "extreme"}, format="json").status_code, 400)

    def test_users_cannot_see_each_others_screenings(self):
        body = self.complete()
        other = self.client_for(self.make_user(email="other@test.ng"))
        self.assertEqual(other.get(f"/api/screenings/{body['id']}/").status_code, 404)
        self.assertEqual(other.get("/api/screenings/").json()["count"], 0)

    def test_history_and_delete(self):
        body = self.complete()
        history = self.api.get("/api/screenings/").json()
        self.assertEqual(history["count"], 1)
        self.assertEqual(history["results"][0]["top_finding"], "Malaria (uncomplicated)")
        self.assertEqual(self.api.delete(f"/api/screenings/{body['id']}/").status_code, 204)
        self.assertFalse(ScreeningSession.objects.exists())

    def test_report_result(self):
        body = self.complete()
        res = self.api.post(f"/api/screenings/{body['id']}/result/report/", {"reason": "inaccurate", "details": "I tested negative"}, format="json")
        self.assertEqual(res.status_code, 201)
        self.assertEqual(ResultReport.objects.count(), 1)

    def test_description_is_encrypted_at_rest(self):
        self.complete({**START, "description": "pain behind my eyes"})
        with connection.cursor() as cur:
            cur.execute("SELECT description FROM screenings_screeningsession")
            raw = cur.fetchone()[0]
        self.assertTrue(raw.startswith("enc1:"))
        self.assertNotIn("pain", raw)
        self.assertEqual(ScreeningSession.objects.get().description, "pain behind my eyes")

    def test_only_patients_can_screen(self):
        admin = self.client_for(self.make_user(email="a@test.ng", role="admin"))
        self.assertEqual(admin.post("/api/screenings/", START, format="json").status_code, 403)
        from rest_framework.test import APIClient

        self.assertIn(APIClient().get("/api/screenings/").status_code, (401, 403))


class FollowUpTests(EngineTestCase):
    def setUp(self):
        self.user = self.make_user()
        self.api = self.client_for(self.user)

    def finish(self, data):
        res = self.api.post("/api/screenings/", data, format="json").json()
        if res["status"] == "awaiting_answers":
            res = self.api.post(f"/api/screenings/{res['id']}/responses/", {"finish": True}, format="json").json()
        return res

    def test_follow_up_created_and_due_later(self):
        from .models import FollowUp

        body = self.finish(START)
        self.assertFalse(body["follow_up"]["is_due"])
        self.assertEqual(self.api.get("/api/screenings/follow-ups/").json(), [])
        FollowUp.objects.update(due_at=timezone.now())
        due = self.api.get("/api/screenings/follow-ups/").json()
        self.assertEqual(len(due), 1)
        self.assertEqual(self.user.notifications.filter(kind="follow_up.due").count(), 1)
        self.api.get("/api/screenings/follow-ups/")  # no duplicate reminder
        self.assertEqual(self.user.notifications.filter(kind="follow_up.due").count(), 1)

    def test_emergency_follow_up_is_sooner(self):
        body = self.finish({"symptoms": ["fever", "stiff_neck"], "duration": "less_than_day", "severity": "severe"})
        from datetime import datetime

        due = datetime.fromisoformat(body["follow_up"]["due_at"].replace("Z", "+00:00"))
        self.assertLess((due - timezone.now()).total_seconds(), 7 * 3600)

    def test_answer_worse_gives_escalation(self):
        body = self.finish(START)
        res = self.api.post(f"/api/screenings/{body['id']}/follow-up/", {"response": "worse", "saw_health_worker": False}, format="json").json()
        self.assertEqual(res["follow_up"]["response"], "worse")
        self.assertEqual(res["advice"]["level"], "act")
        self.assertNotIn("{EMERGENCY}", " ".join(res["advice"]["steps"]))
        self.assertEqual(self.api.get("/api/screenings/follow-ups/").json(), [])

    def test_other_users_cannot_answer(self):
        body = self.finish(START)
        other = self.client_for(self.make_user(email="o@test.ng"))
        self.assertEqual(other.post(f"/api/screenings/{body['id']}/follow-up/", {"response": "better"}, format="json").status_code, 404)
