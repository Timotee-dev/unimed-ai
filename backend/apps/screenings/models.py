import uuid

from django.conf import settings
from django.db import models

from apps.core.fields import EncryptedTextField


class ScreeningQuestion(models.Model):
    class Kind(models.TextChoices):
        YES_NO = "yes_no", "Yes / No / Not sure"
        CHOICE = "choice", "Single choice"
        NUMBER = "number", "Number"

    class Purpose(models.TextChoices):
        CONTEXT = "context", "Context (duration, severity, pregnancy)"
        SAFETY = "safety", "Safety check for a warning sign"
        DISCRIMINATIVE = "discriminative", "Helps tell conditions apart"

    code = models.SlugField(max_length=80, unique=True)
    text = models.CharField(max_length=255)
    help_text = models.CharField(max_length=255, blank=True)
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.YES_NO)
    options = models.JSONField(default=list, blank=True, help_text='For choice questions: [{"value": "...", "label": "..."}]')
    symptom = models.OneToOneField("symptoms.Symptom", null=True, blank=True, on_delete=models.CASCADE, related_name="question")
    purpose = models.CharField(max_length=20, choices=Purpose.choices, default=Purpose.DISCRIMINATIVE)
    min_value = models.FloatField(null=True, blank=True)
    max_value = models.FloatField(null=True, blank=True)
    order = models.PositiveSmallIntegerField(default=100)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "code"]

    def __str__(self):
        return self.text


class ScreeningSession(models.Model):
    class Status(models.TextChoices):
        AWAITING_ANSWERS = "awaiting_answers", "Waiting for follow-up answers"
        COMPLETED = "completed", "Completed"
        EMERGENCY = "emergency", "Stopped: emergency warning sign"
        CANCELLED = "cancelled", "Cancelled"

    class Duration(models.TextChoices):
        LESS_THAN_DAY = "less_than_day", "Less than a day"
        ONE_TO_THREE = "1_3_days", "1 to 3 days"
        FOUR_TO_SEVEN = "4_7_days", "4 to 7 days"
        MORE_THAN_WEEK = "more_than_week", "More than a week"

    class Severity(models.TextChoices):
        MILD = "mild", "Mild: I can carry on as normal"
        MODERATE = "moderate", "Moderate: it's affecting my day"
        SEVERE = "severe", "Severe: I can barely function"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="screenings")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.AWAITING_ANSWERS, db_index=True)
    description = EncryptedTextField(blank=True, default="", help_text="What the user typed in their own words")
    duration = models.CharField(max_length=20, choices=Duration.choices)
    severity = models.CharField(max_length=20, choices=Severity.choices)
    temperature_c = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    is_pregnant = models.BooleanField(null=True, blank=True)
    # Snapshot of profile facts at the time of screening (age band, sex, genotype)
    context = models.JSONField(default=dict, blank=True)
    area = models.ForeignKey("surveillance.CampusArea", null=True, blank=True, on_delete=models.SET_NULL, related_name="screenings",
                             help_text="Optional hostel or area, used only for anonymous outbreak counts")
    round = models.PositiveSmallIntegerField(default=0)
    pending_question_codes = models.JSONField(default=list, blank=True)
    model_version = models.ForeignKey("ai_engine.AIModelVersion", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "-created_at"])]

    def __str__(self):
        return f"Screening {self.public_id} ({self.status})"


class SessionSymptom(models.Model):
    class Source(models.TextChoices):
        SELECTED = "selected", "Selected by the user"
        EXTRACTED = "extracted", "Recognised from the user's description"
        ANSWERED = "answered", "From a follow-up answer"

    session = models.ForeignKey(ScreeningSession, on_delete=models.CASCADE, related_name="symptom_entries")
    symptom = models.ForeignKey("symptoms.Symptom", on_delete=models.PROTECT, related_name="+")
    present = models.BooleanField(default=True)
    source = models.CharField(max_length=20, choices=Source.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("session", "symptom")]


class ScreeningResponse(models.Model):
    session = models.ForeignKey(ScreeningSession, on_delete=models.CASCADE, related_name="responses")
    question = models.ForeignKey(ScreeningQuestion, on_delete=models.PROTECT, related_name="+")
    value = models.JSONField()
    round = models.PositiveSmallIntegerField(default=1)
    answered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("session", "question")]
        ordering = ["answered_at"]


class ScreeningResult(models.Model):
    class Outcome(models.TextChoices):
        ASSESSMENT = "assessment", "Screening assessment"
        EMERGENCY = "emergency", "Emergency warning"
        INSUFFICIENT = "insufficient", "Not enough information"

    class Urgency(models.TextChoices):
        SELF_CARE = "self_care", "Self-care at home"
        SEE_SOON = "see_soon", "See a health worker within 1 to 3 days"
        URGENT = "urgent", "Get seen today"
        EMERGENCY = "emergency", "Emergency: act now"

    session = models.OneToOneField(ScreeningSession, on_delete=models.CASCADE, related_name="result")
    outcome = models.CharField(max_length=20, choices=Outcome.choices)
    urgency = models.CharField(max_length=20, choices=Urgency.choices, db_index=True)
    headline = models.CharField(max_length=255)
    explanation = models.TextField()
    next_steps = models.JSONField(default=list)
    avoid = models.JSONField(default=list)
    seek_care_if = models.JSONField(default=list)
    sources = models.JSONField(default=list)
    uncertainty_note = models.TextField(blank=True)
    first_aid = models.JSONField(default=dict, blank=True, help_text="First-aid guides, symptom relief and medicine advice shown with the result")
    engine_trace = models.JSONField(default=dict, blank=True, help_text="Internal: inputs, scores and rules that produced this result")
    disclaimer_version = models.CharField(max_length=20)
    created_at = models.DateTimeField(auto_now_add=True)


class RiskIndicator(models.Model):
    class Kind(models.TextChoices):
        CONDITION_MATCH = "condition_match", "Possible condition"
        WARNING_SIGN = "warning_sign", "Warning sign"
        RISK_FACTOR = "risk_factor", "Personal risk factor"

    class Strength(models.TextChoices):
        STRONG = "strong", "Strong pattern match"
        MODERATE = "moderate", "Possible match"
        WEAK = "weak", "Less likely"

    result = models.ForeignKey(ScreeningResult, on_delete=models.CASCADE, related_name="indicators")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    condition = models.ForeignKey("medical_guidelines.Condition", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    rule = models.ForeignKey("ai_engine.RedFlagRule", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    label = models.CharField(max_length=200)
    strength = models.CharField(max_length=20, choices=Strength.choices, blank=True)
    model_score = models.FloatField(null=True, blank=True, help_text="Internal model score. Not a probability of disease; never shown as one.")
    explanation = models.TextField(blank=True)
    supporting_symptoms = models.JSONField(default=list, blank=True)
    rank = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["rank"]


class ResultReport(models.Model):
    """A user flagging a result as wrong, unsafe or offensive (Google Play AI content policy)."""

    class Reason(models.TextChoices):
        INACCURATE = "inaccurate", "The result seems wrong"
        UNSAFE = "unsafe", "The advice seems unsafe"
        OFFENSIVE = "offensive", "Offensive or inappropriate"
        OTHER = "other", "Something else"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        REVIEWED = "reviewed", "Reviewed"

    result = models.ForeignKey(ScreeningResult, on_delete=models.CASCADE, related_name="reports")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    reason = models.CharField(max_length=20, choices=Reason.choices)
    details = models.TextField(blank=True, max_length=1000)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    created_at = models.DateTimeField(auto_now_add=True)


class FollowUp(models.Model):
    """'How are you feeling now?' check-in after a screening."""

    class Response(models.TextChoices):
        BETTER = "better", "Better"
        SAME = "same", "About the same"
        WORSE = "worse", "Worse"

    session = models.OneToOneField(ScreeningSession, on_delete=models.CASCADE, related_name="follow_up")
    due_at = models.DateTimeField(db_index=True)
    response = models.CharField(max_length=10, choices=Response.choices, blank=True)
    saw_health_worker = models.BooleanField(null=True, blank=True)
    note = models.TextField(blank=True, max_length=1000)
    answered_at = models.DateTimeField(null=True, blank=True)
    reminded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["due_at"]
