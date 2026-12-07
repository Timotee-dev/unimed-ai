import re

from django.core import mail
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.emails import make_verification_token
from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.users.models import ConsentRecord, UserProfile

REG = {"first_name": "Ada", "last_name": "Obi", "email": "ada@test.ng", "password": "Kola-nut-77", "accept_terms": True, "accept_data_processing": True}


class AuthTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_register_creates_profile_consents_and_sends_verification(self):
        res = self.client.post("/api/auth/register/", REG, format="json")
        self.assertEqual(res.status_code, 201)
        user = User.objects.get(email="ada@test.ng")
        self.assertEqual(user.role, "patient")
        self.assertFalse(user.email_verified)
        self.assertTrue(UserProfile.objects.filter(user=user).exists())
        self.assertEqual(ConsentRecord.objects.filter(user=user).count(), 2)
        self.assertEqual(len(mail.outbox), 1)
        self.assertTrue(AuditLog.objects.filter(action="auth.register").exists())

    def test_register_rejects_duplicate_email_and_weak_password(self):
        self.client.post("/api/auth/register/", REG, format="json")
        dup = APIClient().post("/api/auth/register/", {**REG, "email": "ADA@test.ng"}, format="json")
        self.assertEqual(dup.status_code, 400)
        weak = APIClient().post("/api/auth/register/", {**REG, "email": "b@test.ng", "password": "12345678"}, format="json")
        self.assertEqual(weak.status_code, 400)
        self.assertIn("error", weak.json())

    def test_register_requires_consent(self):
        res = self.client.post("/api/auth/register/", {**REG, "accept_data_processing": False}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_login_failure_is_generic_and_audited(self):
        User.objects.create_user(email="x@test.ng", password="Kola-nut-77")
        res = self.client.post("/api/auth/login/", {"email": "x@test.ng", "password": "wrong"}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.json()["error"]["message"], "Email or password is incorrect.")
        self.assertTrue(AuditLog.objects.filter(action="auth.login_failed").exists())

    def test_mobile_login_returns_working_token(self):
        User.objects.create_user(email="m@test.ng", password="Kola-nut-77")
        res = self.client.post("/api/auth/login/", {"email": "m@test.ng", "password": "Kola-nut-77", "client": "mobile"}, format="json")
        token = res.json()["token"]
        api = APIClient()
        api.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        self.assertEqual(api.get("/api/users/me/").status_code, 200)
        api.post("/api/auth/logout/")
        self.assertIn(api.get("/api/users/me/").status_code, (401, 403))

    def test_email_verification(self):
        user = User.objects.create_user(email="v@test.ng", password="Kola-nut-77")
        res = self.client.post("/api/auth/verify-email/", {"token": make_verification_token(user)}, format="json")
        self.assertEqual(res.status_code, 200)
        user.refresh_from_db()
        self.assertTrue(user.email_verified)
        bad = self.client.post("/api/auth/verify-email/", {"token": "nonsense"}, format="json")
        self.assertEqual(bad.status_code, 400)

    def test_password_reset_flow(self):
        User.objects.create_user(email="r@test.ng", password="Kola-nut-77")
        res = self.client.post("/api/auth/password-reset/", {"email": "r@test.ng"}, format="json")
        self.assertEqual(res.status_code, 200)
        # Unknown emails get the same answer
        self.assertEqual(self.client.post("/api/auth/password-reset/", {"email": "nobody@test.ng"}, format="json").status_code, 200)
        link = re.search(r"uid=(\S+)&token=(\S+)", mail.outbox[0].body)
        uid, token = link.group(1), link.group(2)
        done = self.client.post("/api/auth/password-reset/confirm/", {"uid": uid, "token": token, "new_password": "Plantain-chips-9"}, format="json")
        self.assertEqual(done.status_code, 200)
        self.assertTrue(self.client.login(username="r@test.ng", password="Plantain-chips-9"))
        again = self.client.post("/api/auth/password-reset/confirm/", {"uid": uid, "token": token, "new_password": "Another-pass-8"}, format="json")
        self.assertEqual(again.status_code, 400)

    def test_session_api_enforces_csrf(self):
        User.objects.create_user(email="c@test.ng", password="Kola-nut-77")
        client = APIClient(enforce_csrf_checks=True)
        client.get("/api/auth/csrf/")
        csrf = client.cookies["csrftoken"].value
        res = client.post("/api/auth/login/", {"email": "c@test.ng", "password": "Kola-nut-77"}, format="json", HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(res.status_code, 200)
        no_token = client.patch("/api/users/me/", {"first_name": "New"}, format="json")
        self.assertEqual(no_token.status_code, 403)


class MobileAppTests(TestCase):
    """The Android app loads its pages from https://localhost and signs in with a token."""

    APP = "https://localhost"

    def test_app_sign_up_returns_token_without_a_session(self):
        client = APIClient(enforce_csrf_checks=True)
        res = client.post("/api/auth/register/", {**REG, "client": "mobile"}, format="json")
        self.assertEqual(res.status_code, 201)
        self.assertNotIn("sessionid", client.cookies)
        api = APIClient(enforce_csrf_checks=True, HTTP_AUTHORIZATION=f"Token {res.json()['token']}")
        self.assertEqual(api.get("/api/users/me/").json()["email"], "ada@test.ng")
        # Token requests don't need a CSRF token.
        self.assertEqual(api.patch("/api/users/me/", {"first_name": "Adaeze"}, format="json").status_code, 200)

    def test_cors_is_open_to_the_app_only_and_only_for_the_api(self):
        preflight = self.client.options("/api/auth/login/", HTTP_ORIGIN=self.APP, HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
                                        HTTP_ACCESS_CONTROL_REQUEST_HEADERS="authorization, content-type")
        self.assertEqual(preflight.status_code, 204)
        self.assertEqual(preflight["Access-Control-Allow-Origin"], self.APP)
        self.assertIn("Authorization", preflight["Access-Control-Allow-Headers"])
        self.assertNotIn("Access-Control-Allow-Credentials", preflight)
        res = self.client.get("/api/health/config/", HTTP_ORIGIN=self.APP)
        self.assertEqual(res["Access-Control-Allow-Origin"], self.APP)
        self.assertIn("Origin", res["Vary"])
        other = self.client.get("/api/health/config/", HTTP_ORIGIN="https://evil.example")
        self.assertNotIn("Access-Control-Allow-Origin", other)
        page = self.client.get("/", HTTP_ORIGIN=self.APP)
        self.assertNotEqual(page.get("Access-Control-Allow-Origin"), self.APP)

    def test_password_reset_signs_the_app_out(self):
        from rest_framework.authtoken.models import Token

        user = User.objects.create_user(email="t@test.ng", password="Kola-nut-77")
        token = APIClient().post("/api/auth/login/", {"email": "t@test.ng", "password": "Kola-nut-77", "client": "mobile"}, format="json").json()["token"]
        self.client.post("/api/auth/password-reset/", {"email": "t@test.ng"}, format="json")
        uid, reset = re.search(r"uid=(\S+)&token=(\S+)", mail.outbox[0].body).groups()
        self.client.post("/api/auth/password-reset/confirm/", {"uid": uid, "token": reset, "new_password": "Plantain-chips-9"}, format="json")
        self.assertFalse(Token.objects.filter(user=user).exists())
        stale = APIClient(HTTP_AUTHORIZATION=f"Token {token}").get("/api/users/me/")
        self.assertEqual(stale.status_code, 403)
        # The app looks for this message to know it must sign in again.
        self.assertEqual(stale.json()["error"]["message"], "Invalid token.")


class AccountDeletionTests(TestCase):
    def test_delete_account_requires_password_and_removes_data(self):
        user = User.objects.create_user(email="d@test.ng", password="Kola-nut-77")
        UserProfile.objects.create(user=user, allergies="penicillin")
        client = APIClient()
        client.force_authenticate(user)
        self.assertEqual(client.delete("/api/users/me/", {"password": "wrong"}, format="json").status_code, 400)
        self.assertEqual(client.delete("/api/users/me/", {"password": "Kola-nut-77"}, format="json").status_code, 204)
        self.assertFalse(User.objects.filter(email="d@test.ng").exists())
        self.assertFalse(UserProfile.objects.filter(user_id=user.pk).exists())
        self.assertTrue(AuditLog.objects.filter(action="user.account_deleted").exists())
