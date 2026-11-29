from django.conf import settings
from django.db import models

from apps.core.fields import EncryptedTextField


class HealthcareProfessional(models.Model):
    class Profession(models.TextChoices):
        DOCTOR = "doctor", "Medical doctor"
        NURSE = "nurse", "Nurse / midwife"
        PHARMACIST = "pharmacist", "Pharmacist"
        CHEW = "chew", "Community health worker"
        OTHER = "other", "Other licensed professional"

    class Regulator(models.TextChoices):
        MDCN = "MDCN", "Medical and Dental Council of Nigeria"
        NMCN = "NMCN", "Nursing and Midwifery Council of Nigeria"
        PCN = "PCN", "Pharmacists Council of Nigeria"
        CHPRBN = "CHPRBN", "Community Health Practitioners Registration Board"
        OTHER = "OTHER", "Other"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="professional_profile")
    profession = models.CharField(max_length=20, choices=Profession.choices)
    regulator = models.CharField(max_length=10, choices=Regulator.choices)
    license_number = models.CharField(max_length=40)
    institution = models.CharField(max_length=150)
    specialty = models.CharField(max_length=100, blank=True)
    is_verified = models.BooleanField(default=False, db_index=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    accepting_cases = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.get_full_name()} ({self.get_profession_display()})"


def verification_upload_path(instance, filename):
    """No longer used. Kept because migration 0001 refers to it."""
    return f"verification/{instance.professional_id}/{filename}"


class ProfessionalVerification(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    professional = models.ForeignKey(HealthcareProfessional, on_delete=models.CASCADE, related_name="verifications")
    # Licence documents are kept in the database, not on disk: they survive redeploys on hosts
    # with temporary disks, stay private, and are only served to admins through an audited endpoint.
    document_name = models.CharField(max_length=150, blank=True)
    document_type = models.CharField(max_length=40, blank=True)
    document_size = models.PositiveIntegerField(default=0)
    document_data = models.BinaryField(null=True, blank=True, editable=False)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    reviewer_notes = models.TextField(blank=True)
    submitted_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-submitted_at"]


class ProfessionalReview(models.Model):
    class Recommendation(models.TextChoices):
        SELF_CARE = "self_care", "Self-care is appropriate"
        CLINIC_VISIT = "clinic_visit", "Visit the health centre for assessment"
        URGENT_CARE = "urgent_care", "Seek urgent care today"
        EMERGENCY = "emergency", "Go to emergency now"
        TESTS = "tests", "Get specific tests done"

    referral = models.OneToOneField("referrals.Referral", on_delete=models.CASCADE, related_name="review")
    professional = models.ForeignKey(HealthcareProfessional, on_delete=models.PROTECT, related_name="reviews")
    assessment_notes = EncryptedTextField()
    advice_to_patient = EncryptedTextField()
    recommendation = models.CharField(max_length=20, choices=Recommendation.choices)
    agrees_with_screening = models.BooleanField(null=True, help_text="Used to monitor model quality")
    created_at = models.DateTimeField(auto_now_add=True)
