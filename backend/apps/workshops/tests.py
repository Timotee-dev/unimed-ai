from datetime import timedelta

from django.core import mail
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.audit.models import AuditLog

from .models import Booking, Workshop


class WorkshopTests(TestCase):
    def setUp(self):
        self.future = Workshop.objects.create(starts_at=timezone.now() + timedelta(days=7), venue="Hostel A common room", capacity=2, trainer="Nurse T. Ade")
        self.past = Workshop.objects.create(starts_at=timezone.now() - timedelta(days=1), venue="Lecture room 2")
        self.hidden = Workshop.objects.create(starts_at=timezone.now() + timedelta(days=3), venue="Room 3", is_published=False)
        self.client = APIClient()

    def book(self, workshop=None, **extra):
        body = {"full_name": "Funmi  Ade", "phone": "0803 123 4567", **extra}
        return self.client.post(f"/api/workshops/{(workshop or self.future).pk}/book/", body, format="json")

    def admin(self):
        admin = User.objects.create_user(email="a@test.ng", password="x", role="admin")
        c = APIClient()
        c.force_authenticate(admin)
        return c

    def test_public_list_shows_only_upcoming_published(self):
        data = self.client.get("/api/workshops/").json()
        self.assertEqual([w["id"] for w in data["workshops"]], [self.future.pk])
        self.assertEqual(data["workshops"][0]["seats_left"], 2)
        self.assertNotIn("capacity", data["workshops"][0])
        self.assertTrue(data["payment_instructions"])

    def test_booking_reserves_a_place_and_emails(self):
        res = self.book(email="funmi@test.ng")
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertTrue(data["reference"].startswith("WS-"))
        self.assertEqual(data["full_name"], "Funmi Ade")
        self.assertEqual(data["status"], "pending")
        b = Booking.objects.get()
        self.assertEqual(b.phone, "08031234567")
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(b.reference, mail.outbox[0].body)

    def test_phone_formats_and_validation(self):
        self.assertEqual(self.book(phone="+234 803 123 4567").status_code, 201)
        self.assertEqual(Booking.objects.get().phone, "08031234567")
        self.assertEqual(self.book(phone="12345").status_code, 400)

    def test_same_phone_cannot_book_twice(self):
        self.book()
        res = self.book(phone="2348031234567")
        self.assertEqual(res.status_code, 400)
        self.assertIn("already has a place", res.json()["error"]["message"])

    def test_full_past_and_hidden_workshops_refuse(self):
        self.book(phone="08031111111")
        self.book(phone="08032222222")
        self.assertIn("full", self.book(phone="08033333333").json()["error"]["message"])
        self.assertEqual(self.book(self.past).status_code, 400)
        self.assertEqual(self.book(self.hidden).status_code, 404)

    def test_cancelled_booking_frees_the_seat(self):
        self.book(phone="08031111111")
        self.book(phone="08032222222")
        Booking.objects.filter(phone="08031111111").update(status="cancelled")
        self.assertEqual(self.book(phone="08033333333").status_code, 201)

    def test_honeypot_saves_nothing(self):
        self.assertEqual(self.book(website="http://spam").status_code, 201)
        self.assertFalse(Booking.objects.exists())

    def test_lookup_needs_the_right_phone(self):
        ref = self.book().json()["reference"]
        self.assertEqual(self.client.get(f"/api/workshops/booking/?ref={ref}&phone=08031234567").status_code, 200)
        self.assertEqual(self.client.get(f"/api/workshops/booking/?ref={ref[3:].lower()}&phone=0803 123 4567").status_code, 200)
        self.assertEqual(self.client.get(f"/api/workshops/booking/?ref={ref}&phone=08039999999").status_code, 404)
        self.assertEqual(self.client.get(f"/api/workshops/booking/?ref={ref}").status_code, 404)

    def test_certificate_only_after_attendance(self):
        ref = self.book().json()["reference"]
        url = f"/api/workshops/certificate/?ref={ref}&phone=08031234567"
        self.assertEqual(self.client.get(url).status_code, 403)
        Booking.objects.update(status="attended")
        data = self.client.get(url).json()
        self.assertEqual(data["full_name"], "Funmi Ade")
        self.assertEqual(data["trainer"], "Nurse T. Ade")
        self.assertTrue(data["certificate_number"].startswith("UAI-"))

    def test_admin_only(self):
        self.assertIn(self.client.get("/api/workshops/admin/").status_code, (401, 403))
        patient = User.objects.create_user(email="p@test.ng", password="x")
        c = APIClient()
        c.force_authenticate(patient)
        self.assertEqual(c.get("/api/workshops/admin/").status_code, 403)

    def test_admin_creates_workshop_and_records_payment(self):
        c = self.admin()
        res = c.post("/api/workshops/admin/", {"starts_at": (timezone.now() + timedelta(days=10)).isoformat(), "venue": "Hall B"}, format="json")
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.json()["price"], 3000)
        self.book()
        b = Booking.objects.get()
        res = c.patch(f"/api/workshops/admin/bookings/{b.pk}/", {"status": "paid"}, format="json")
        self.assertEqual(res.json()["amount_paid"], 3000)
        self.assertEqual(res.json()["payment_method"], "cash")
        b.refresh_from_db()
        self.assertIsNotNone(b.paid_at)
        summary = next(w for w in c.get("/api/workshops/admin/").json() if w["id"] == self.future.pk)
        self.assertEqual((summary["paid"], summary["money_received"]), (1, 3000))
        self.assertTrue(AuditLog.objects.filter(action="admin.workshop_booking_updated").exists())

    def test_admin_csv_export_and_delete_rules(self):
        c = self.admin()
        self.book()
        res = c.get(f"/api/workshops/admin/{self.future.pk}/bookings/?export=csv")
        self.assertEqual(res["Content-Type"], "text/csv")
        self.assertIn("Funmi Ade", res.content.decode())
        self.assertEqual(c.delete(f"/api/workshops/admin/{self.future.pk}/").status_code, 400)
        self.assertEqual(c.delete(f"/api/workshops/admin/{self.hidden.pk}/").status_code, 204)
