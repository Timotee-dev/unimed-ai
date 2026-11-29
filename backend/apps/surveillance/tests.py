from django.utils import timezone

from apps.core.testing import EngineTestCase
from apps.notifications.models import Notification
from apps.professionals.models import HealthcareProfessional

from .models import CampusArea, OutbreakAlert


class OutbreakTests(EngineTestCase):
    def setUp(self):
        self.area = CampusArea.objects.create(name="Hostel A")
        self.other = CampusArea.objects.create(name="Hostel B")
        self.admin = self.make_user(email="admin@test.ng", role="admin")
        doc = self.make_user(email="doc@test.ng", role="professional")
        HealthcareProfessional.objects.create(user=doc, profession="doctor", regulator="MDCN", license_number="1", institution="UHC", is_verified=True, verified_at=timezone.now())
        self.doc = doc

    def screen(self, symptoms, area, email):
        api = self.client_for(self.make_user(email=email))
        res = api.post("/api/screenings/", {"symptoms": symptoms, "duration": "1_3_days", "severity": "moderate", "area": area.pk}, format="json").json()
        if res["status"] == "awaiting_answers":
            api.post(f"/api/screenings/{res['id']}/responses/", {"finish": True}, format="json")
        return res

    def test_single_fever_with_bleeding_raises_high_alert_and_notifies_staff(self):
        self.screen(["fever", "unusual_bleeding"], self.area, "s1@test.ng")
        alert = OutbreakAlert.objects.get(signal="vhf")
        self.assertEqual(alert.area, self.area)
        self.assertTrue(Notification.objects.filter(user=self.admin, kind="outbreak.alert").exists())
        self.assertTrue(Notification.objects.filter(user=self.doc, kind="outbreak.alert").exists())

    def test_threshold_counts_per_area(self):
        for i in range(2):
            self.screen(["diarrhoea", "vomiting", "dehydration_signs"], self.area, f"a{i}@test.ng")
        self.screen(["diarrhoea", "vomiting", "dehydration_signs"], self.other, "b0@test.ng")
        self.assertFalse(OutbreakAlert.objects.filter(signal="watery_diarrhoea").exists())
        self.screen(["diarrhoea", "vomiting", "dehydration_signs"], self.area, "a3@test.ng")
        alert = OutbreakAlert.objects.get(signal="watery_diarrhoea")
        self.assertEqual((alert.area, alert.count), (self.area, 3))
        # Further cases update the same alert rather than creating more
        self.screen(["diarrhoea", "vomiting", "dehydration_signs"], self.area, "a4@test.ng")
        self.assertEqual(OutbreakAlert.objects.filter(signal="watery_diarrhoea").count(), 1)
        self.assertEqual(OutbreakAlert.objects.get(signal="watery_diarrhoea").count, 4)

    def test_overview_access_and_no_identities(self):
        self.screen(["fever", "unusual_bleeding"], self.area, "s2@test.ng")
        patient = self.client_for(self.make_user(email="nosy@test.ng"))
        self.assertEqual(patient.get("/api/surveillance/").status_code, 403)
        data = self.client_for(self.doc).get("/api/surveillance/").json()
        vhf = next(s for s in data["signals"] if s["code"] == "vhf")
        self.assertEqual(vhf["by_area"][0], {"area": "Hostel A", "count": 1, "over": True})
        self.assertNotIn("s2@test.ng", str(data))
        alert_id = data["alerts"][0]["id"]
        res = self.client_for(self.admin).post(f"/api/surveillance/alerts/{alert_id}/", {"status": "acknowledged", "note": "Called NCDC"}, format="json")
        self.assertEqual(res.json()["status"], "acknowledged")

    def test_area_is_optional_and_validated(self):
        api = self.client_for(self.make_user(email="x@test.ng"))
        ok = api.post("/api/screenings/", {"symptoms": ["fever", "headache"], "duration": "1_3_days", "severity": "mild"}, format="json")
        self.assertEqual(ok.status_code, 201)
        bad = api.post("/api/screenings/", {"symptoms": ["fever"], "duration": "1_3_days", "severity": "mild", "area": 9999}, format="json")
        self.assertEqual(bad.status_code, 400)


class DefaultAreaTests(EngineTestCase):
    def test_default_areas_are_offered_to_signed_in_users_only(self):
        self.assertEqual(self.client.get("/api/surveillance/areas/").status_code, 403)
        api = self.client_for(self.make_user(email="s@test.ng"))
        names = [a["name"] for a in api.get("/api/surveillance/areas/").json()]
        self.assertIn("On-campus hostel", names)

    def test_browser_may_ask_for_location_and_microphone_but_not_camera(self):
        policy = self.client.get("/api/health/config/")["Permissions-Policy"]
        self.assertIn("geolocation=(self)", policy)
        self.assertIn("microphone=(self)", policy)
        self.assertIn("camera=()", policy)
