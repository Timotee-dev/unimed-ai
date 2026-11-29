from django.conf import settings
from django.db import models

from apps.medical_guidelines.models import ReviewStatus


class AIModelVersion(models.Model):
    """A trained screening model artefact and its evaluation results."""

    version = models.CharField(max_length=40, unique=True)
    algorithm = models.CharField(max_length=120)
    artifact_path = models.CharField(max_length=255)
    artifact_sha256 = models.CharField(max_length=64)
    knowledge_fingerprint = models.CharField(max_length=64, help_text="Hash of the knowledge base the model was trained on")
    training_summary = models.JSONField(default=dict, blank=True)
    metrics = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=False, db_index=True)
    clinical_validation_status = models.CharField(max_length=20, choices=ReviewStatus.choices, default=ReviewStatus.PENDING)
    notes = models.TextField(blank=True)
    trained_at = models.DateTimeField(auto_now_add=True)
    activated_at = models.DateTimeField(null=True, blank=True)
    activated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-trained_at"]

    def __str__(self):
        return f"{self.version}{' (active)' if self.is_active else ''}"


class RedFlagRule(models.Model):
    """
    Deterministic emergency rule. Rules run before (and independently of) the ML model,
    so a missed prediction can never hide an emergency warning sign.
    """

    class Level(models.TextChoices):
        EMERGENCY = "emergency", "Emergency: act now"
        URGENT = "urgent", "Urgent: get seen today"

    code = models.CharField(max_length=40, unique=True)
    title = models.CharField(max_length=150)
    level = models.CharField(max_length=20, choices=Level.choices)
    kind = models.CharField(max_length=20, default="medical", help_text="'crisis' shows mental-health crisis support")
    logic = models.JSONField(help_text='{"all": [...], "any": [...], "context": {...}}')
    message = models.TextField()
    actions = models.JSONField(default=list)
    first_aid = models.JSONField(default=list, blank=True, help_text="Codes of first-aid guides to show when this rule fires")
    source = models.CharField(max_length=255)
    review_status = models.CharField(max_length=20, choices=ReviewStatus.choices, default=ReviewStatus.PENDING)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    clinician = models.CharField(max_length=150, blank=True, help_text="Name and title of the clinician who reviewed it")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["level", "code"]

    def __str__(self):
        return f"{self.code}: {self.title}"
