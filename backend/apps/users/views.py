from django.contrib.auth import logout
from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import record

from .models import ConsentRecord, UserProfile
from .serializers import ConsentSerializer, MeSerializer


class MeView(APIView):
    def get(self, request):
        UserProfile.objects.get_or_create(user=request.user)
        return Response(MeSerializer(request.user).data)

    def patch(self, request):
        UserProfile.objects.get_or_create(user=request.user)
        serializer = MeSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        record("user.profile_updated", request, fields=sorted(request.data.keys()))
        return Response(MeSerializer(request.user).data)

    def delete(self, request):
        """Delete the account and all associated health data (NDPA right to erasure)."""
        password = request.data.get("password", "")
        user = request.user
        if not user.check_password(password):
            return Response({"error": {"status": 400, "message": "Enter your password to confirm deletion.", "fields": {"password": ["Incorrect password."]}}}, status=400)
        if user.role == "admin" and user.__class__.objects.filter(role="admin", is_active=True).count() <= 1:
            return Response({"error": {"status": 400, "message": "You are the only administrator. Assign another admin first.", "fields": {}}}, status=400)

        user_id = user.pk
        record("user.account_deleted", request, actor=None, deleted_user_id=user_id)
        with transaction.atomic():
            Token.objects.filter(user=user).delete()
            logout(request)
            user.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ConsentListView(APIView):
    def get(self, request):
        return Response(ConsentSerializer(request.user.consents.all(), many=True).data)


class ConsentWithdrawView(APIView):
    def post(self, request, pk):
        consent = request.user.consents.filter(pk=pk, withdrawn_at__isnull=True).first()
        if consent is None:
            return Response({"error": {"status": 404, "message": "Consent not found.", "fields": {}}}, status=404)
        if consent.kind in (ConsentRecord.Kind.TERMS, ConsentRecord.Kind.DATA_PROCESSING):
            return Response({"error": {"status": 400, "message": "This consent is required to use the service. To withdraw it, delete your account.", "fields": {}}}, status=400)
        consent.withdrawn_at = timezone.now()
        consent.save(update_fields=["withdrawn_at"])
        # Withdrawing sharing consent closes any open referral that depends on it.
        from apps.referrals.models import Referral

        Referral.objects.filter(consent=consent).exclude(status__in=["reviewed", "closed", "cancelled"]).update(status="cancelled")
        record("user.consent_withdrawn", request, target=consent)
        return Response(ConsentSerializer(consent).data)
