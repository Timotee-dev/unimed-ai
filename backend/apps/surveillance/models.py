from django.conf import settings
from django.db import models


class CampusArea(models.Model):
    """A hostel, residential area or campus that screenings can optionally be tagged with."""

    name = models.CharField(max_length=100, unique=True)
    is_active = models.BooleanField(default=True)
    order = models.PositiveSmallIntegerField(default=100)

    class Meta:
        ordering = ["order", "name"]

    def __str__(self):
        return self.name


class OutbreakAlert(models.Model):
    """A cluster of similar screenings in one area, raised for the health centre. Counts only, no identities."""

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        ACKNOWLEDGED = "acknowledged", "Being looked into"
        CLOSED = "closed", "Closed"

    signal = models.CharField(max_length=40, db_index=True)
    area = models.ForeignKey(CampusArea, null=True, blank=True, on_delete=models.SET_NULL, related_name="alerts")
    window_start = models.DateField()
    count = models.PositiveIntegerField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN, db_index=True)
    note = models.TextField(blank=True)
    handled_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["signal", "area", "window_start"], name="one_alert_per_signal_area_window")]
