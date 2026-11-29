from django.conf import settings
from rest_framework import serializers

from apps.core.contacts import fill

from .models import ResultReport, ScreeningQuestion, ScreeningResult, ScreeningSession

DISCLAIMER = (
    "This is a preliminary screening, not a medical diagnosis. It is based only on what you reported "
    "and can be wrong. If you are worried, or your symptoms get worse, see a qualified health worker."
)
URGENCY_HINT = {
    "self_care": "You can look after this at home for now. Watch for the signs listed below.",
    "see_soon": "Not an emergency, but it should be checked and possibly tested.",
    "urgent": "Visit the health centre or a hospital before the day ends.",
    "emergency": "Call {EMERGENCY} or go to the nearest emergency unit.",
}


class StartScreeningSerializer(serializers.Serializer):
    symptoms = serializers.ListField(child=serializers.SlugField(), required=False, default=list, max_length=25)
    description = serializers.CharField(required=False, allow_blank=True, max_length=1000, default="")
    duration = serializers.ChoiceField(choices=ScreeningSession.Duration.choices)
    severity = serializers.ChoiceField(choices=ScreeningSession.Severity.choices)
    temperature_c = serializers.DecimalField(max_digits=4, decimal_places=1, required=False, allow_null=True, min_value=34, max_value=43)
    is_pregnant = serializers.BooleanField(required=False, allow_null=True, default=None)
    area = serializers.IntegerField(required=False, allow_null=True, default=None)

    def validate_area(self, value):
        from apps.surveillance.models import CampusArea

        if value is not None and not CampusArea.objects.filter(pk=value, is_active=True).exists():
            raise serializers.ValidationError("Choose an area from the list.")
        return value


class AnswerSerializer(serializers.Serializer):
    symptom = serializers.SlugField()
    answer = serializers.ChoiceField(choices=["yes", "no", "unsure"])


class SubmitAnswersSerializer(serializers.Serializer):
    answers = AnswerSerializer(many=True, required=False, default=list)
    finish = serializers.BooleanField(required=False, default=False)


class QuestionSerializer(serializers.ModelSerializer):
    symptom = serializers.CharField(source="symptom.code")
    symptom_name = serializers.CharField(source="symptom.name")
    is_warning_sign = serializers.BooleanField(source="symptom.is_red_flag")

    class Meta:
        model = ScreeningQuestion
        fields = ["symptom", "symptom_name", "text", "help_text", "is_warning_sign"]


def reported_symptoms(session):
    return [
        {"code": e.symptom.code, "name": e.symptom.name, "present": e.present, "source": e.source, "source_label": e.get_source_display()}
        for e in session.symptom_entries.select_related("symptom").order_by("-present", "created_at")
    ]


class ResultSerializer(serializers.ModelSerializer):
    urgency_label = serializers.CharField(source="get_urgency_display")
    urgency_hint = serializers.SerializerMethodField()
    kind = serializers.SerializerMethodField()
    ai_findings = serializers.SerializerMethodField()
    warning_signs = serializers.SerializerMethodField()
    risk_factors = serializers.SerializerMethodField()
    clinical_guidance = serializers.SerializerMethodField()
    model = serializers.SerializerMethodField()
    professional_assessment = serializers.SerializerMethodField()
    disclaimer = serializers.SerializerMethodField()

    class Meta:
        model = ScreeningResult
        fields = [
            "outcome", "urgency", "urgency_label", "urgency_hint", "kind", "headline", "explanation", "uncertainty_note", "first_aid",
            "ai_findings", "warning_signs", "risk_factors", "clinical_guidance", "model", "professional_assessment",
            "disclaimer", "created_at",
        ]

    def get_urgency_hint(self, obj):
        return fill(URGENCY_HINT.get(obj.urgency, ""))

    def get_kind(self, obj):
        return obj.engine_trace.get("kind", "medical")

    def _indicators(self, obj, kind):
        return [i for i in obj.indicators.all() if i.kind == kind]

    def get_ai_findings(self, obj):
        # Deliberately no numeric score: model confidence is not a probability of disease.
        return [
            {"condition": i.condition.code if i.condition else None, "label": i.label, "strength": i.strength,
             "strength_label": i.get_strength_display(), "explanation": i.explanation}
            for i in self._indicators(obj, "condition_match")
        ]

    def get_warning_signs(self, obj):
        return [{"code": i.rule.code if i.rule else None, "label": i.label, "explanation": i.explanation} for i in self._indicators(obj, "warning_sign")]

    def get_risk_factors(self, obj):
        return [i.label for i in self._indicators(obj, "risk_factor")]

    def get_clinical_guidance(self, obj):
        return {"next_steps": obj.next_steps, "avoid": obj.avoid, "seek_care_if": obj.seek_care_if, "sources": obj.sources}

    def get_model(self, obj):
        version = obj.session.model_version
        return {
            "version": version.version if version else None,
            "method": obj.engine_trace.get("scoring"),
            "clinically_validated": bool(version and version.clinical_validation_status == "approved"),
        }

    def get_professional_assessment(self, obj):
        referral = obj.session.referrals.filter(review__isnull=False).select_related("review__professional__user").first()
        if not referral:
            return None
        review = referral.review
        return {
            "professional": review.professional.user.get_full_name(),
            "profession": review.professional.get_profession_display(),
            "recommendation": review.get_recommendation_display(),
            "advice": review.advice_to_patient,
            "reviewed_at": review.created_at,
        }

    def get_disclaimer(self, obj):
        return DISCLAIMER


class ScreeningSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id")
    status_label = serializers.CharField(source="get_status_display")
    duration_label = serializers.CharField(source="get_duration_display")
    severity_label = serializers.CharField(source="get_severity_display")
    reported_symptoms = serializers.SerializerMethodField()
    questions = serializers.SerializerMethodField()
    result = serializers.SerializerMethodField()
    referral = serializers.SerializerMethodField()
    follow_up = serializers.SerializerMethodField()
    area_name = serializers.SerializerMethodField()

    class Meta:
        model = ScreeningSession
        fields = [
            "id", "status", "status_label", "description", "duration", "duration_label", "severity", "severity_label",
            "temperature_c", "is_pregnant", "area_name", "round", "reported_symptoms", "questions", "result", "referral",
            "follow_up", "created_at", "completed_at",
        ]

    def get_follow_up(self, obj):
        return follow_up_data(getattr(obj, "follow_up", None))

    def get_area_name(self, obj):
        return obj.area.name if obj.area_id else None

    def get_reported_symptoms(self, obj):
        return reported_symptoms(obj)

    def get_questions(self, obj):
        if obj.status != ScreeningSession.Status.AWAITING_ANSWERS:
            return []
        from .services import _questions_for

        return QuestionSerializer(_questions_for(obj.pending_question_codes), many=True).data

    def get_result(self, obj):
        result = getattr(obj, "result", None)
        return ResultSerializer(result).data if result else None

    def get_referral(self, obj):
        referral = obj.referrals.exclude(status="cancelled").first()
        if not referral:
            return None
        return {"id": referral.pk, "status": referral.status, "status_label": referral.get_status_display()}


class ScreeningListSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id")
    status_label = serializers.CharField(source="get_status_display")
    top_finding = serializers.SerializerMethodField()
    urgency = serializers.SerializerMethodField()
    urgency_label = serializers.SerializerMethodField()
    outcome = serializers.SerializerMethodField()
    symptoms = serializers.SerializerMethodField()

    class Meta:
        model = ScreeningSession
        fields = ["id", "status", "status_label", "created_at", "duration", "severity", "outcome", "urgency", "urgency_label", "top_finding", "symptoms"]

    def _result(self, obj):
        return getattr(obj, "result", None)

    def get_top_finding(self, obj):
        r = self._result(obj)
        if not r:
            return None
        if r.outcome == "emergency":
            return r.headline
        first = next((i for i in r.indicators.all() if i.kind == "condition_match"), None)
        return first.label if first else r.headline

    def get_urgency(self, obj):
        r = self._result(obj)
        return r.urgency if r else None

    def get_urgency_label(self, obj):
        r = self._result(obj)
        return r.get_urgency_display() if r else None

    def get_outcome(self, obj):
        r = self._result(obj)
        return r.outcome if r else None

    def get_symptoms(self, obj):
        return [e.symptom.name for e in obj.symptom_entries.all() if e.present]


class ResultReportSerializer(serializers.ModelSerializer):
    class Meta:
        model = ResultReport
        fields = ["id", "reason", "details", "status", "created_at"]
        read_only_fields = ["id", "status", "created_at"]


def follow_up_data(f):
    if f is None:
        return None
    from django.utils import timezone

    return {
        "due_at": f.due_at, "is_due": f.answered_at is None and f.due_at <= timezone.now(),
        "response": f.response or None, "response_label": f.get_response_display() if f.response else None,
        "saw_health_worker": f.saw_health_worker, "note": f.note, "answered_at": f.answered_at,
    }


def disclaimer_version():
    return settings.SCREENING["DISCLAIMER_VERSION"]
