import io
import os
import tempfile

from django.core.management import call_command
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.audit.models import AuditLog

from .models import HealthFacility


class FacilityTests(TestCase):
    def setUp(self):
        HealthFacility.objects.create(name="Far Hospital", kind="hospital", address="x", latitude=7.20, longitude=4.90, has_emergency_unit=True)
        HealthFacility.objects.create(name="Near Pharmacy", kind="pharmacy", address="y", latitude=7.091, longitude=4.841)
        HealthFacility.objects.create(name="No Location Clinic", kind="clinic", address="z")
        HealthFacility.objects.create(name="Closed Down", kind="clinic", address="z", is_active=False)

    def test_public_list_sorted_by_distance(self):
        data = APIClient().get("/api/care/facilities/?lat=7.09&lng=4.84").json()
        self.assertEqual([f["name"] for f in data], ["Near Pharmacy", "Far Hospital", "No Location Clinic"])
        self.assertLess(data[0]["distance_km"], 1)
        self.assertIsNone(data[2]["distance_km"])

    def test_filters(self):
        api = APIClient()
        self.assertEqual([f["name"] for f in api.get("/api/care/facilities/?emergency=1").json()], ["Far Hospital"])
        self.assertEqual(len(api.get("/api/care/facilities/?kind=pharmacy").json()), 1)

    def test_only_admins_can_edit(self):
        patient = User.objects.create_user(email="p@test.ng", password="x")
        api = APIClient()
        api.force_authenticate(patient)
        self.assertEqual(api.post("/api/care/admin/facilities/", {"name": "X", "kind": "clinic", "address": "a"}, format="json").status_code, 403)
        admin = User.objects.create_user(email="a@test.ng", password="x", role="admin")
        api.force_authenticate(admin)
        res = api.post("/api/care/admin/facilities/", {"name": "New Clinic", "kind": "clinic", "address": "a", "latitude": 7.1}, format="json")
        self.assertEqual(res.status_code, 400)  # latitude without longitude
        res = api.post("/api/care/admin/facilities/", {"name": "New Clinic", "kind": "clinic", "address": "a", "phone": "0800"}, format="json")
        self.assertEqual(res.status_code, 201)
        self.assertTrue(AuditLog.objects.filter(action="admin.facility_created").exists())

    def test_csv_import_skips_example_rows(self):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as fh:
            fh.write("name,kind,address,town,phone,latitude,longitude,open_24h,has_emergency_unit,hours,services,verified_on\n")
            fh.write("EXAMPLE Thing,clinic,a,Ondo,,,,,,,,\n")
            fh.write("Real Health Centre,health_centre,Campus,Ondo,0800,7.09,4.84,yes,no,24 hours,first aid,2026-12-01\n")
        call_command("import_facilities", fh.name, stdout=io.StringIO())
        os.remove(fh.name)
        hc = HealthFacility.objects.get(name="Real Health Centre")
        self.assertTrue(hc.open_24h)
        self.assertFalse(HealthFacility.objects.filter(name__startswith="EXAMPLE").exists())
