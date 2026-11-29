from django.db import models


class HealthFacility(models.Model):
    """A place to get care. Entered and checked by the team, never invented by the system."""

    class Kind(models.TextChoices):
        HOSPITAL = "hospital", "Hospital"
        HEALTH_CENTRE = "health_centre", "Health centre"
        CLINIC = "clinic", "Clinic"
        PHARMACY = "pharmacy", "Pharmacy"
        LABORATORY = "laboratory", "Laboratory"

    name = models.CharField(max_length=150)
    kind = models.CharField(max_length=20, choices=Kind.choices, db_index=True)
    address = models.CharField(max_length=255)
    town = models.CharField(max_length=80, default="Ondo", db_index=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    open_24h = models.BooleanField(default=False)
    hours = models.CharField(max_length=120, blank=True, help_text="e.g. Mon to Sat, 8am to 8pm")
    services = models.CharField(max_length=255, blank=True, help_text="e.g. emergency, maternity, malaria test")
    has_emergency_unit = models.BooleanField(default=False)
    verified_on = models.DateField(null=True, blank=True, help_text="When someone last confirmed the details by visiting or calling")
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["town", "name"]
        verbose_name_plural = "health facilities"

    def __str__(self):
        return self.name
