from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import record
from apps.core.permissions import IsVerifiedProfessional
from apps.notifications.services import notify
from apps.referrals.models import Referral
from apps.screenings.serializers import ResultSerializer, reported_symptoms

from .models import HealthcareProfessional, ProfessionalReview, ProfessionalVerification

MAX_DOC_BYTES = 5 * 1024 * 1024
# Checked against the file's first bytes, not just the name or the browser's claim.
SIGNATURES = {b"%PDF": "application/pdf", b"\x89PNG": "image/png", b"\xff\xd8\xff": "image/jpeg"}


def sniff(head):
    for magic, mime in SIGNATURES.items():
        if head.startswith(magic):
            return mime
    return None


class ApplySerializer(serializers.Serializer):
    profession = serializers.ChoiceField(choices=HealthcareProfessional.Profession.choices)
    regulator = serializers.ChoiceField(choices=HealthcareProfessional.Regulator.choices)
    license_number = serializers.CharField(max_length=40)
    institution = serializers.CharField(max_length=150)
    specialty = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    document = serializers.FileField(required=False)

    def validate_document(self, file):
        if file.size > MAX_DOC_BYTES:
            raise serializers.ValidationError("The file must be 5 MB or smaller.")
        head = file.read(8)
        file.seek(0)
        if sniff(head) is None:
            raise serializers.ValidationError("Upload a PDF, JPG or PNG.")
        return file


class ProfessionalSerializer(serializers.ModelSerializer):
    profession_label = serializers.CharField(source="get_profession_display", read_only=True)
    verification_status = serializers.SerializerMethodField()

    class Meta:
        model = HealthcareProfessional
        fields = ["profession", "profession_label", "regulator", "license_number", "institution", "specialty",
                  "is_verified", "verified_at", "accepting_cases", "verification_status"]
        read_only_fields = ["profession", "regulator", "license_number", "institution", "is_verified", "verified_at"]

    def get_verification_status(self, obj):
        latest = obj.verifications.first()
        return {"status": latest.status, "notes": latest.reviewer_notes} if latest else None


class ApplyView(APIView):
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    @transaction.atomic
    def post(self, request):
        if request.user.role == "admin":
            return Response({"error": {"status": 400, "message": "Administrator accounts can't apply as professionals.", "fields": {}}}, status=400)
        existing = getattr(request.user, "professional_profile", None)
        if existing and (existing.is_verified or existing.verifications.filter(status="pending").exists()):
            return Response({"error": {"status": 400, "message": "You already have an application or a verified profile.", "fields": {}}}, status=400)

        serializer = ApplySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        document = data.pop("document", None)
        professional, _ = HealthcareProfessional.objects.update_or_create(user=request.user, defaults={**data, "is_verified": False})
        verification = ProfessionalVerification(professional=professional)
        if document:
            data = document.read()
            verification.document_data = data
            verification.document_type = sniff(data[:8])
            verification.document_size = len(data)
            verification.document_name = (document.name or "document").rsplit("/", 1)[-1][:150]
        verification.save()
        record("professional.applied", request, target=verification)
        return Response(ProfessionalSerializer(professional).data, status=status.HTTP_201_CREATED)


class MyProfessionalProfileView(APIView):
    def get(self, request):
        professional = getattr(request.user, "professional_profile", None)
        if professional is None:
            return Response({"error": {"status": 404, "message": "No professional profile.", "fields": {}}}, status=404)
        return Response(ProfessionalSerializer(professional).data)

    def patch(self, request):
        professional = getattr(request.user, "professional_profile", None)
        if professional is None or not professional.is_verified:
            return Response({"error": {"status": 403, "message": "Only verified professionals can change this.", "fields": {}}}, status=403)
        serializer = ProfessionalSerializer(professional, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


def case_summary(referral, me):
    session = referral.session
    result = getattr(session, "result", None)
    return {
        "id": referral.pk,
        "status": referral.status,
        "status_label": referral.get_status_display(),
        "assigned_to_me": referral.professional_id == me.pk,
        "patient_first_name": referral.patient.first_name,
        "urgency": result.urgency if result else None,
        "urgency_label": result.get_urgency_display() if result else None,
        "headline": result.headline if result else None,
        "created_at": referral.created_at,
    }


class CaseListView(APIView):
    permission_classes = [IsVerifiedProfessional]

    def get(self, request):
        me = request.user.professional_profile
        scope = request.query_params.get("scope", "mine")
        qs = Referral.objects.select_related("patient", "session__result")
        if scope == "pool":
            qs = qs.filter(status=Referral.Status.REQUESTED, professional__isnull=True)
        elif scope == "done":
            qs = qs.filter(professional=me, status__in=[Referral.Status.REVIEWED, Referral.Status.CLOSED])
        else:
            qs = qs.filter(professional=me, status=Referral.Status.ASSIGNED)
        return Response([case_summary(r, me) for r in qs[:100]])


class CaseDetailView(APIView):
    permission_classes = [IsVerifiedProfessional]

    def get(self, request, pk):
        me = request.user.professional_profile
        referral = get_object_or_404(
            Referral.objects.select_related("patient__profile", "session__result", "consent"),
            Q(professional=me), pk=pk,
        )
        if not referral.consent.is_active:
            return Response({"error": {"status": 403, "message": "The patient has withdrawn consent for this case.", "fields": {}}}, status=403)

        session = referral.session
        profile = getattr(referral.patient, "profile", None)
        patient = {"first_name": referral.patient.first_name, "age": getattr(profile, "age", None), "sex": getattr(profile, "sex", "")}
        if referral.share_profile and profile:
            patient.update({
                "genotype": profile.genotype, "blood_group": profile.blood_group, "allergies": profile.allergies,
                "chronic_conditions": profile.chronic_conditions, "current_medications": profile.current_medications,
            })
        answers = [{"question": r.question.text, "answer": r.value} for r in session.responses.select_related("question")]
        review = getattr(referral, "review", None)
        record("professional.case_viewed", request, target=referral)
        return Response({
            **case_summary(referral, me),
            "patient": patient,
            "patient_note": referral.patient_note,
            "screening": {
                "id": str(session.public_id), "created_at": session.created_at, "description": session.description,
                "duration": session.get_duration_display(), "severity": session.get_severity_display(),
                "temperature_c": session.temperature_c, "is_pregnant": session.is_pregnant,
                "reported_symptoms": reported_symptoms(session), "answers": answers,
            },
            "ai_result": ResultSerializer(session.result).data if hasattr(session, "result") else None,
            "review": {
                "assessment_notes": review.assessment_notes, "advice_to_patient": review.advice_to_patient,
                "recommendation": review.recommendation, "agrees_with_screening": review.agrees_with_screening, "created_at": review.created_at,
            } if review else None,
        })


class CaseClaimView(APIView):
    permission_classes = [IsVerifiedProfessional]

    @transaction.atomic
    def post(self, request, pk):
        me = request.user.professional_profile
        referral = get_object_or_404(Referral.objects.select_for_update(), pk=pk, status=Referral.Status.REQUESTED, professional__isnull=True)
        referral.professional = me
        referral.status = Referral.Status.ASSIGNED
        referral.save(update_fields=["professional", "status", "updated_at"])
        record("professional.case_claimed", request, target=referral)
        return Response(case_summary(referral, me))


class ReviewSerializer(serializers.Serializer):
    assessment_notes = serializers.CharField(max_length=4000)
    advice_to_patient = serializers.CharField(max_length=2000)
    recommendation = serializers.ChoiceField(choices=ProfessionalReview.Recommendation.choices)
    agrees_with_screening = serializers.BooleanField(required=False, allow_null=True, default=None)


class CaseReviewView(APIView):
    permission_classes = [IsVerifiedProfessional]

    @transaction.atomic
    def post(self, request, pk):
        me = request.user.professional_profile
        referral = get_object_or_404(Referral.objects.select_for_update(), pk=pk, professional=me, status=Referral.Status.ASSIGNED)
        if not referral.consent.is_active:
            return Response({"error": {"status": 403, "message": "The patient has withdrawn consent for this case.", "fields": {}}}, status=403)
        serializer = ReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ProfessionalReview.objects.create(referral=referral, professional=me, **serializer.validated_data)
        referral.status = Referral.Status.REVIEWED
        referral.save(update_fields=["status", "updated_at"])
        notify(referral.patient, "referral.reviewed", "A health professional has reviewed your screening",
               link=f"/app/screening/result/?id={referral.session.public_id}", email=True)
        record("professional.case_reviewed", request, target=referral, recommendation=serializer.validated_data["recommendation"])
        return Response({"ok": True, "status": referral.status})
