from django.conf import settings
from django.db import models

from apps.core.fields import EncryptedTextField


class Referral(models.Model):
    class Status(models.TextChoices):
        REQUESTED = "requested", "Waiting for a professional"
        ASSIGNED = "assigned", "Assigned to a professional"
        REVIEWED = "reviewed", "Reviewed"
        CLOSED = "closed", "Closed"
        CANCELLED = "cancelled", "Cancelled"

    OPEN_STATUSES = [Status.REQUESTED, Status.ASSIGNED]

    session = models.ForeignKey("screenings.ScreeningSession", on_delete=models.CASCADE, related_name="referrals")
    patient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="referrals")
    professional = models.ForeignKey("professionals.HealthcareProfessional", null=True, blank=True, on_delete=models.SET_NULL, related_name="cases")
    consent = models.ForeignKey("users.ConsentRecord", on_delete=models.PROTECT, related_name="+")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.REQUESTED, db_index=True)
    patient_note = EncryptedTextField(blank=True, default="")
    share_profile = models.BooleanField(default=True, help_text="Patient agreed to share profile health details too")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Referral #{self.pk} ({self.status})"
