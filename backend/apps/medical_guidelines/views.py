from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Condition, MedicalGuideline


class GuidelineSerializer(serializers.ModelSerializer):
    class Meta:
        model = MedicalGuideline
        fields = ["code", "title", "kind", "summary", "steps", "tags", "source_name", "source_url", "review_status", "updated_at"]


class ConditionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Condition
        fields = ["code", "name", "category", "summary", "baseline_urgency"]


class EducationListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        items = MedicalGuideline.objects.filter(kind=MedicalGuideline.Kind.EDUCATION)
        return Response(GuidelineSerializer(items, many=True).data)


class EducationDetailView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, code):
        item = get_object_or_404(MedicalGuideline, code=code, kind=MedicalGuideline.Kind.EDUCATION)
        return Response(GuidelineSerializer(item).data)


class SupportedConditionsView(APIView):
    """Public list of what the screening engine can and can't recognise."""

    permission_classes = [AllowAny]

    def get(self, request):
        return Response(ConditionSerializer(Condition.objects.filter(is_active=True), many=True).data)
