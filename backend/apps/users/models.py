from datetime import date

from django.conf import settings
from django.db import models

from apps.core.fields import EncryptedTextField


class UserProfile(models.Model):
    class Sex(models.TextChoices):
        FEMALE = "female", "Female"
        MALE = "male", "Male"

    class Genotype(models.TextChoices):
        AA = "AA", "AA"
        AS = "AS", "AS"
        AC = "AC", "AC"
        SS = "SS", "SS"
        SC = "SC", "SC"
        UNKNOWN = "unknown", "I don't know"

    class BloodGroup(models.TextChoices):
        A_POS = "A+", "A+"
        A_NEG = "A-", "A-"
        B_POS = "B+", "B+"
        B_NEG = "B-", "B-"
        AB_POS = "AB+", "AB+"
        AB_NEG = "AB-", "AB-"
        O_POS = "O+", "O+"
        O_NEG = "O-", "O-"
        UNKNOWN = "unknown", "I don't know"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    phone = models.CharField(max_length=20, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    sex = models.CharField(max_length=10, choices=Sex.choices, blank=True)
    genotype = models.CharField(max_length=10, choices=Genotype.choices, blank=True)
    blood_group = models.CharField(max_length=10, choices=BloodGroup.choices, blank=True)
    allergies = EncryptedTextField(blank=True, default="")
    chronic_conditions = EncryptedTextField(blank=True, default="")
    current_medications = EncryptedTextField(blank=True, default="")
    emergency_contact_name = models.CharField(max_length=120, blank=True)
    emergency_contact_phone = models.CharField(max_length=20, blank=True)
    matric_or_staff_number = models.CharField(max_length=30, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Profile of {self.user}"

    @property
    def age(self):
        if not self.date_of_birth:
            return None
        today = date.today()
        dob = self.date_of_birth
        return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))

    @property
    def completion(self):
        fields = [self.phone, self.date_of_birth, self.sex, self.genotype, self.blood_group, self.emergency_contact_phone]
        filled = sum(1 for f in fields if f)
        return round(filled / len(fields) * 100)


class ConsentRecord(models.Model):
    class Kind(models.TextChoices):
        TERMS = "terms", "Terms of use"
        DATA_PROCESSING = "data_processing", "Processing of health data"
        SHARE_WITH_PROFESSIONAL = "share_with_professional", "Share a screening with a healthcare professional"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="consents")
    kind = models.CharField(max_length=40, choices=Kind.choices)
    version = models.CharField(max_length=20)
    granted = models.BooleanField(default=True)
    scope = models.CharField(max_length=120, blank=True, help_text="e.g. the screening a sharing consent applies to")
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    withdrawn_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "kind"])]

    def __str__(self):
        return f"{self.user} {self.kind} v{self.version}"

    @property
    def is_active(self):
        return self.granted and self.withdrawn_at is None
