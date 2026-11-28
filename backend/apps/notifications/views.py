from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import ContactMessage, Notification


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ["id", "kind", "title", "body", "link", "read_at", "created_at"]


class NotificationListView(APIView):
    def get(self, request):
        qs = request.user.notifications.all()[:50]
        unread = request.user.notifications.filter(read_at__isnull=True).count()
        return Response({"unread": unread, "results": NotificationSerializer(qs, many=True).data})


class NotificationReadView(APIView):
    def post(self, request, pk=None):
        qs = request.user.notifications.filter(read_at__isnull=True)
        if pk is not None:
            qs = qs.filter(pk=pk)
        qs.update(read_at=timezone.now())
        return Response({"ok": True})


class ContactSerializer(serializers.ModelSerializer):
    website = serializers.CharField(required=False, allow_blank=True, write_only=True)  # honeypot

    class Meta:
        model = ContactMessage
        fields = ["name", "email", "subject", "message", "website"]


class ContactView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "contact"

    def post(self, request):
        serializer = ContactSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if serializer.validated_data.pop("website", ""):
            return Response({"ok": True}, status=status.HTTP_201_CREATED)
        serializer.save()
        return Response({"ok": True}, status=status.HTTP_201_CREATED)
