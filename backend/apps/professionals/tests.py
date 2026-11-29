from django.utils import timezone

from apps.audit.models import AuditLog
from apps.core.testing import EngineTestCase
from apps.professionals.models import HealthcareProfessional, ProfessionalVerification
from apps.referrals.models import Referral

START = {"symptoms": ["fever", "chills", "headache"], "duration": "1_3_days", "severity": "moderate"}


class ReferralAndReviewTests(EngineTestCase):
    def setUp(self):
        self.patient = self.make_user(genotype="AS", allergies="penicillin")
        self.api = self.client_for(self.patient)
        self.doctor = self.make_user(email="doc@test.ng", role="professional")
        self.pro = HealthcareProfessional.objects.create(
            user=self.doctor, profession="doctor", regulator="MDCN", license_number="X1", institution="UHC", is_verified=True, verified_at=timezone.now()
        )
        self.doc_api = self.client_for(self.doctor)
        res = self.api.post("/api/screenings/", START, format="json").json()
        self.screening = self.api.post(f"/api/screenings/{res['id']}/responses/", {"finish": True}, format="json").json()

    def refer(self, **extra):
        return self.api.post("/api/referrals/", {"screening": self.screening["id"], "note": "Worse at night", "consent": True, **extra}, format="json")

    def test_referral_requires_consent(self):
        res = self.api.post("/api/referrals/", {"screening": self.screening["id"], "consent": False}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_full_review_cycle(self):
        res = self.refer()
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.json()["status"], "assigned")
        self.assertEqual(self.refer().status_code, 400)  # can't share twice

        cases = self.doc_api.get("/api/professionals/cases/").json()
        self.assertEqual(len(cases), 1)
        case = self.doc_api.get(f"/api/professionals/cases/{cases[0]['id']}/").json()
        self.assertEqual(case["patient"]["allergies"], "penicillin")
        self.assertEqual(case["patient_note"], "Worse at night")
        self.assertTrue(AuditLog.objects.filter(action="professional.case_viewed").exists())

        review = self.doc_api.post(f"/api/professionals/cases/{case['id']}/review/", {
            "assessment_notes": "Likely malaria", "advice_to_patient": "Get an RDT at the health centre today.",
            "recommendation": "tests", "agrees_with_screening": True,
        }, format="json")
        self.assertEqual(review.status_code, 200)
        result = self.api.get(f"/api/screenings/{self.screening['id']}/result/").json()
        self.assertEqual(result["professional_assessment"]["advice"], "Get an RDT at the health centre today.")
        self.assertEqual(self.patient.notifications.count(), 1)

    def test_profile_not_shared_when_patient_declines(self):
        self.refer(share_profile=False)
        case_id = Referral.objects.get().pk
        case = self.doc_api.get(f"/api/professionals/cases/{case_id}/").json()
        self.assertNotIn("allergies", case["patient"])

    def test_withdrawn_consent_blocks_access(self):
        self.refer()
        referral = Referral.objects.get()
        self.api.post(f"/api/users/me/consents/{referral.consent_id}/withdraw/")
        self.assertEqual(self.doc_api.get(f"/api/professionals/cases/{referral.pk}/").status_code, 403)
        referral.refresh_from_db()
        self.assertEqual(referral.status, "cancelled")

    def test_other_professionals_cannot_open_case(self):
        self.refer()
        other = self.make_user(email="doc2@test.ng", role="professional")
        HealthcareProfessional.objects.create(user=other, profession="nurse", regulator="NMCN", license_number="X2", institution="UHC", is_verified=True)
        self.assertEqual(self.client_for(other).get(f"/api/professionals/cases/{Referral.objects.get().pk}/").status_code, 404)

    def test_unverified_professional_has_no_access(self):
        pending = self.make_user(email="new@test.ng", role="professional")
        HealthcareProfessional.objects.create(user=pending, profession="nurse", regulator="NMCN", license_number="X3", institution="UHC")
        self.assertEqual(self.client_for(pending).get("/api/professionals/cases/").status_code, 403)
        self.assertEqual(self.api.get("/api/professionals/cases/").status_code, 403)


class VerificationTests(EngineTestCase):
    train_model = False

    def test_apply_then_admin_approves(self):
        applicant = self.make_user(email="nurse@test.ng")
        res = self.client_for(applicant).post("/api/professionals/apply/", {
            "profession": "nurse", "regulator": "NMCN", "license_number": "RN-123", "institution": "FMC Owo"}, format="json")
        self.assertEqual(res.status_code, 201)
        admin = self.client_for(self.make_user(email="admin@test.ng", role="admin"))
        pending = admin.get("/api/admin/verifications/").json()["results"]
        self.assertEqual(len(pending), 1)
        admin.post(f"/api/admin/verifications/{pending[0]['id']}/decide/", {"decision": "approved"}, format="json")
        applicant.refresh_from_db()
        self.assertEqual(applicant.role, "professional")
        self.assertTrue(applicant.professional_profile.is_verified)
        self.assertEqual(ProfessionalVerification.objects.get().status, "approved")


class VerificationDocumentTests(EngineTestCase):
    train_model = False

    def apply(self, user, content, name="licence.pdf", content_type="application/pdf"):
        from django.core.files.uploadedfile import SimpleUploadedFile

        upload = SimpleUploadedFile(name, content, content_type=content_type)
        return self.client_for(user).post("/api/professionals/apply/", {
            "profession": "doctor", "regulator": "MDCN", "license_number": "MD-1", "institution": "UHC", "document": upload,
        }, format="multipart")

    def test_document_stored_privately_and_downloadable_by_admin_only(self):
        applicant = self.make_user(email="doc3@test.ng")
        pdf = b"%PDF-1.4 fake licence content"
        self.assertEqual(self.apply(applicant, pdf).status_code, 201)
        v = ProfessionalVerification.objects.get()
        self.assertEqual(bytes(v.document_data), pdf)
        self.assertEqual(v.document_type, "application/pdf")

        url = f"/api/admin/verifications/{v.pk}/document/"
        self.assertEqual(self.client_for(applicant).get(url).status_code, 403)
        admin = self.client_for(self.make_user(email="boss@test.ng", role="admin"))
        res = admin.get(url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.content, pdf)
        self.assertIn("attachment", res["Content-Disposition"])
        self.assertTrue(AuditLog.objects.filter(action="admin.verification_document_viewed").exists())
        listing = admin.get("/api/admin/verifications/").json()["results"][0]
        self.assertEqual(listing["document_url"], url)

    def test_rejects_files_that_are_not_really_pdf_or_images(self):
        applicant = self.make_user(email="doc4@test.ng")
        res = self.apply(applicant, b"MZ\x90\x00 pretend exe", name="licence.pdf")
        self.assertEqual(res.status_code, 400)
        self.assertFalse(ProfessionalVerification.objects.exists())
