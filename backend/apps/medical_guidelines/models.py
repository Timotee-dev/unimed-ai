from django.conf import settings
from django.db import models


class ReviewStatus(models.TextChoices):
    PENDING = "pending", "Pending clinical review"
    APPROVED = "approved", "Clinically reviewed"
    CHANGES_REQUESTED = "changes_requested", "Changes requested"


class Condition(models.Model):
    """A condition the screening engine is able to recognise."""

    class Urgency(models.TextChoices):
        SELF_CARE = "self_care", "Self-care at home"
        SEE_SOON = "see_soon", "See a health worker within 1 to 3 days"
        URGENT = "urgent", "Get seen today"
        EMERGENCY = "emergency", "Emergency"

    code = models.SlugField(max_length=60, unique=True)
    name = models.CharField(max_length=150)
    category = models.CharField(max_length=40)
    summary = models.TextField()
    baseline_urgency = models.CharField(max_length=20, choices=Urgency.choices)
    relative_prevalence = models.FloatField(default=1.0, help_text="How common this is among students compared with other conditions (1 = average)")
    typical_duration_min_days = models.PositiveSmallIntegerField(default=0)
    typical_duration_max_days = models.PositiveSmallIntegerField(default=14)
    applies_to_sex = models.CharField(max_length=10, blank=True)
    symptoms = models.ManyToManyField("symptoms.Symptom", through="ConditionSymptom", related_name="conditions")
    first_aid = models.JSONField(default=list, blank=True, help_text="Codes of first-aid guides to show with this condition")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class ConditionSymptom(models.Model):
    """How often a symptom is present in people with the condition (0 to 1)."""

    condition = models.ForeignKey(Condition, on_delete=models.CASCADE, related_name="symptom_links")
    symptom = models.ForeignKey("symptoms.Symptom", on_delete=models.CASCADE, related_name="condition_links")
    likelihood = models.DecimalField(max_digits=4, decimal_places=3)

    class Meta:
        unique_together = [("condition", "symptom")]
        constraints = [models.CheckConstraint(condition=models.Q(likelihood__gte=0) & models.Q(likelihood__lte=1), name="likelihood_between_0_and_1")]


class MedicalGuideline(models.Model):
    """Reviewed guidance text shown to users. Every item carries its source."""

    class Kind(models.TextChoices):
        SELF_CARE = "self_care", "Self-care steps"
        AVOID = "avoid", "Things to avoid"
        SEEK_CARE = "seek_care", "When to seek care"
        EDUCATION = "education", "Health education"

    code = models.SlugField(max_length=80, unique=True)
    title = models.CharField(max_length=200)
    kind = models.CharField(max_length=20, choices=Kind.choices, db_index=True)
    condition = models.ForeignKey(Condition, null=True, blank=True, on_delete=models.CASCADE, related_name="guidelines")
    summary = models.TextField(blank=True)
    steps = models.JSONField(default=list, blank=True)
    tags = models.JSONField(default=list, blank=True)
    source_name = models.CharField(max_length=200)
    source_url = models.URLField(blank=True)
    references = models.JSONField(default=list, blank=True, help_text='Extra sources: [{"name": "...", "url": "..."}]')
    review_status = models.CharField(max_length=20, choices=ReviewStatus.choices, default=ReviewStatus.PENDING)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["title"]

    def __str__(self):
        return self.title


class FirstAidProtocol(models.Model):
    """A step-by-step first-aid guide. Public, so it works in an emergency without signing in."""

    class Severity(models.TextChoices):
        EMERGENCY = "emergency", "Emergency"
        URGENT = "urgent", "Urgent"
        MINOR = "minor", "Everyday"

    code = models.SlugField(max_length=60, unique=True)
    title = models.CharField(max_length=150)
    severity = models.CharField(max_length=20, choices=Severity.choices, db_index=True)
    summary = models.TextField(help_text="When to use this guide")
    steps = models.JSONField(default=list)
    do_not = models.JSONField(default=list)
    get_help = models.JSONField(default=list)
    keywords = models.JSONField(default=list, blank=True)
    medicines = models.JSONField(default=list, blank=True)
    tool = models.CharField(max_length=40, blank=True, help_text="Interactive helper, e.g. cpr_metronome")
    order = models.PositiveSmallIntegerField(default=100)
    source_name = models.CharField(max_length=200)
    source_url = models.URLField(blank=True)
    review_status = models.CharField(max_length=20, choices=ReviewStatus.choices, default=ReviewStatus.PENDING)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    clinician = models.CharField(max_length=150, blank=True, help_text="Name and title of the clinician who reviewed it")

    class Meta:
        ordering = ["order", "title"]

    def __str__(self):
        return self.title


class FirstAidTranslation(models.Model):
    """A guide in Nigerian Pidgin or Yoruba. Shown to the public only once approved by a fluent speaker and a clinician."""

    class Language(models.TextChoices):
        PIDGIN = "pcm", "Nigerian Pidgin"
        YORUBA = "yo", "Yor\u00f9b\u00e1"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        APPROVED = "approved", "Approved"

    protocol = models.ForeignKey(FirstAidProtocol, on_delete=models.CASCADE, related_name="translations")
    language = models.CharField(max_length=5, choices=Language.choices)
    title = models.CharField(max_length=150)
    summary = models.TextField(blank=True)
    steps = models.JSONField(default=list)
    do_not = models.JSONField(default=list, blank=True)
    get_help = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    translator = models.CharField(max_length=150, blank=True, help_text="Fluent speaker who checked the wording")
    clinician = models.CharField(max_length=150, blank=True, help_text="Clinician who checked the medical meaning")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["protocol", "language"], name="one_translation_per_language")]
