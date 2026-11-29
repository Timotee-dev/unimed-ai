from collections import Counter

from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import record
from apps.core.permissions import IsAdminRole

from . import services
from .models import CampusArea, OutbreakAlert


class IsHealthStaff(BasePermission):
    message = "Only administrators and verified health professionals can see outbreak data."

    def has_permission(self, request, view):
        u = request.user
        if not (u and u.is_authenticated):
            return False
        if u.role == "admin":
            return True
        profile = getattr(u, "professional_profile", None)
        return u.role == "professional" and bool(profile and profile.is_verified)


class AreaListView(APIView):
    """Areas a user can tag a screening with. Signed-in users only."""

    def get(self, request):
        return Response([{"id": a.pk, "name": a.name} for a in CampusArea.objects.filter(is_active=True)])


def alert_row(a):
    signal = services.BY_CODE.get(a.signal, {})
    return {
        "id": a.pk, "signal": a.signal, "name": signal.get("name", a.signal), "level": signal.get("level"),
        "concern": signal.get("concern"), "action": signal.get("action"), "area": a.area.name if a.area else "Area not given",
        "count": a.count, "window_days": signal.get("window_days"), "window_start": a.window_start, "status": a.status,
        "status_label": a.get_status_display(), "note": a.note, "created_at": a.created_at, "updated_at": a.updated_at,
        "handled_by": a.handled_by.get_full_name() if a.handled_by else None,
    }


class OverviewView(APIView):
    permission_classes = [IsHealthStaff]

    def get(self, request):
        areas = {a.pk: a.name for a in CampusArea.objects.all()}
        rows = []
        for signal in services.SIGNALS:
            per_area = Counter()
            for s in services.recent_sessions(signal["window_days"]):
                if services.matches(signal, *services.session_facts(s)):
                    per_area[areas.get(s.area_id, "Area not given")] += 1
            rows.append({
                "code": signal["code"], "name": signal["name"], "level": signal["level"], "concern": signal["concern"],
                "window_days": signal["window_days"], "threshold": signal["threshold"], "total": sum(per_area.values()),
                "by_area": [{"area": k, "count": v, "over": v >= signal["threshold"]} for k, v in per_area.most_common()],
                "weekly": services.weekly_counts(signal),
            })
        alerts = OutbreakAlert.objects.select_related("area", "handled_by").exclude(status="closed")[:50]
        record("surveillance.viewed", request)
        return Response({"signals": rows, "alerts": [alert_row(a) for a in alerts]})


class AlertUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=OutbreakAlert.Status.choices)
    note = serializers.CharField(required=False, allow_blank=True, max_length=2000)


class AlertUpdateView(APIView):
    permission_classes = [IsHealthStaff]

    def post(self, request, pk):
        alert = get_object_or_404(OutbreakAlert, pk=pk)
        serializer = AlertUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        alert.status = serializer.validated_data["status"]
        if "note" in serializer.validated_data:
            alert.note = serializer.validated_data["note"]
        alert.handled_by = request.user
        alert.save()
        record("surveillance.alert_updated", request, target=alert, status=alert.status)
        return Response(alert_row(alert))


class AreaAdminView(APIView):
    permission_classes = [IsAdminRole]

    def get(self, request):
        return Response([{"id": a.pk, "name": a.name, "is_active": a.is_active} for a in CampusArea.objects.all()])

    def post(self, request):
        name = (request.data.get("name") or "").strip()[:100]
        if not name:
            return Response({"error": {"status": 400, "message": "Enter a name.", "fields": {}}}, status=400)
        area, _ = CampusArea.objects.get_or_create(name=name)
        if "is_active" in request.data:
            area.is_active = bool(request.data["is_active"])
            area.save(update_fields=["is_active"])
        record("admin.area_saved", request, target=area)
        return Response({"id": area.pk, "name": area.name, "is_active": area.is_active})
