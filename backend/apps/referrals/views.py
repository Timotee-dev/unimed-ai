from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import record
from apps.core.permissions import IsPatient
from apps.core.utils import client_ip
from apps.screenings.models import ScreeningSession
from apps.users.models import ConsentRecord

from . import services
from .models import Referral


class CreateReferralSerializer(serializers.Serializer):
    screening = serializers.UUIDField()
    note = serializers.CharField(required=False, allow_blank=True, max_length=1000, default="")
    share_profile = serializers.BooleanField(default=True)
    consent = serializers.BooleanField()

    def validate_consent(self, value):
        if not value:
            raise serializers.ValidationError("You need to agree to share this screening before a professional can see it.")
        return value


class ReferralSerializer(serializers.ModelSerializer):
    screening = serializers.UUIDField(source="session.public_id")
    status_label = serializers.CharField(source="get_status_display")
    professional_name = serializers.SerializerMethodField()

    class Meta:
        model = Referral
        fields = ["id", "screening", "status", "status_label", "patient_note", "share_profile", "professional_name", "created_at", "updated_at"]

    def get_professional_name(self, obj):
        return obj.professional.user.get_full_name() if obj.professional else None


class ReferralListCreateView(APIView):
    permission_classes = [IsPatient]

    def get(self, request):
        qs = Referral.objects.filter(patient=request.user).select_related("session", "professional__user")
        return Response(ReferralSerializer(qs, many=True).data)

    @transaction.atomic
    def post(self, request):
        serializer = CreateReferralSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        session = get_object_or_404(ScreeningSession, public_id=data["screening"], user=request.user)
        if session.status not in (ScreeningSession.Status.COMPLETED, ScreeningSession.Status.EMERGENCY):
            return Response({"error": {"status": 400, "message": "Finish the screening before asking for a review.", "fields": {}}}, status=400)
        if session.referrals.filter(status__in=Referral.OPEN_STATUSES + [Referral.Status.REVIEWED]).exists():
            return Response({"error": {"status": 400, "message": "This screening has already been shared for review.", "fields": {}}}, status=400)

        consent = ConsentRecord.objects.create(
            user=request.user, kind=ConsentRecord.Kind.SHARE_WITH_PROFESSIONAL, version=settings.CONSENT_VERSION,
            granted=True, scope=f"screening:{session.public_id}", ip_address=client_ip(request),
        )
        referral = Referral.objects.create(
            session=session, patient=request.user, consent=consent, patient_note=data["note"], share_profile=data["share_profile"]
        )
        services.assign(referral)
        record("referral.created", request, target=referral)
        return Response(ReferralSerializer(referral).data, status=status.HTTP_201_CREATED)


class ReferralCancelView(APIView):
    permission_classes = [IsPatient]

    def post(self, request, pk):
        referral = get_object_or_404(Referral, pk=pk, patient=request.user)
        if referral.status not in Referral.OPEN_STATUSES:
            return Response({"error": {"status": 400, "message": "This request can no longer be cancelled.", "fields": {}}}, status=400)
        referral.status = Referral.Status.CANCELLED
        referral.save(update_fields=["status", "updated_at"])
        from django.utils import timezone

        ConsentRecord.objects.filter(pk=referral.consent_id).update(withdrawn_at=timezone.now())
        record("referral.cancelled", request, target=referral)
        return Response(ReferralSerializer(referral).data)
