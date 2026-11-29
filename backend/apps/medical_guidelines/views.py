from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.throttling import AnonRateThrottle
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.contacts import emergency_line, fill

from .models import Condition, MedicalGuideline


class PublicReadThrottle(AnonRateThrottle):
    """Public health content must stay reachable for a whole campus sharing one internet address."""

    scope = "public_read"


class GuidelineSerializer(serializers.ModelSerializer):
    class Meta:
        model = MedicalGuideline
        fields = ["code", "title", "kind", "summary", "steps", "tags", "source_name", "source_url", "review_status", "updated_at"]


    def to_representation(self, instance):
        data = super().to_representation(instance)
        for key in ("title", "summary", "steps"):
            data[key] = fill(data[key])
        return data


class ConditionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Condition
        fields = ["code", "name", "category", "summary", "baseline_urgency"]


class EducationListView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [PublicReadThrottle]

    def get(self, request):
        items = MedicalGuideline.objects.filter(kind=MedicalGuideline.Kind.EDUCATION)
        return Response(GuidelineSerializer(items, many=True).data)


class EducationDetailView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [PublicReadThrottle]

    def get(self, request, code):
        item = get_object_or_404(MedicalGuideline, code=code, kind=MedicalGuideline.Kind.EDUCATION)
        return Response(GuidelineSerializer(item).data)


class SupportedConditionsView(APIView):
    """Public list of what the screening engine can and can't recognise."""

    permission_classes = [AllowAny]
    throttle_classes = [PublicReadThrottle]

    def get(self, request):
        return Response(ConditionSerializer(Condition.objects.filter(is_active=True), many=True).data)


class PublicConfigView(APIView):
    """Settings the web and mobile apps need before sign-in, such as the emergency line."""

    permission_classes = [AllowAny]
    throttle_classes = [PublicReadThrottle]

    def get(self, request):
        return Response({"emergency_line": emergency_line(), "ncdc_line": "6232"})


class FirstAidListView(APIView):
    """Every first-aid guide. Public: nobody should have to sign in during an emergency."""

    permission_classes = [AllowAny]
    throttle_classes = [PublicReadThrottle]

    def get(self, request):
        from .models import FirstAidProtocol

        protocols = FirstAidProtocol.objects.prefetch_related("translations")
        if request.query_params.get("full"):
            # Every guide in full, in one response: used to save all guides for offline use.
            return Response([guide_detail(p, with_translations=True) for p in protocols])
        return Response([
            {"code": p.code, "title": p.title, "severity": p.severity, "summary": fill(p.summary), "keywords": p.keywords,
             "languages": approved_languages(p)}
            for p in protocols
        ])


class FirstAidDetailView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [PublicReadThrottle]

    def get(self, request, code):
        from .models import FirstAidProtocol

        protocol = get_object_or_404(FirstAidProtocol.objects.prefetch_related("translations"), code=code)
        return Response(guide_detail(protocol, lang=request.query_params.get("lang"), with_translations=True))


def approved_languages(protocol):
    return [t.language for t in protocol.translations.all() if t.status == "approved"]


def translated_fields(t):
    return {"title": t.title, "summary": fill(t.summary), "steps": fill(t.steps), "do_not": fill(t.do_not),
            "get_help": fill(t.get_help), "translator": t.translator, "translation_clinician": t.clinician}


def guide_detail(protocol, lang=None, with_translations=False):
    from apps.ai_engine.services.first_aid import _medicines, guide_dict

    meds = _medicines()
    data = guide_dict(protocol)
    data["keywords"] = protocol.keywords
    data["language"] = "en"
    data["languages"] = approved_languages(protocol)
    approved = {t.language: t for t in protocol.translations.all() if t.status == "approved"}
    if lang in approved:
        data.update(translated_fields(approved[lang]))
        data["language"] = lang
    if with_translations:
        data["translations"] = {code: translated_fields(t) for code, t in approved.items()}
    data["medicines"] = [
        {"code": m, "name": meds[m]["name"], "for": meds[m]["for"], "dose": meds[m]["dose"], "max": meds[m]["max"],
         "how": meds[m]["how"], "notes": meds[m]["notes"], "avoid_if": [r["reason"] for r in meds[m]["avoid_if"]],
         "source": meds[m]["source"]}
        for m in protocol.medicines if m in meds
    ]
    return data
