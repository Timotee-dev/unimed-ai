import math

from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import record
from apps.core.permissions import IsAdminRole
from apps.medical_guidelines.views import PublicReadThrottle

from .models import HealthFacility


def distance_km(lat1, lng1, lat2, lng2):
    """Great-circle distance (haversine)."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


class FacilitySerializer(serializers.ModelSerializer):
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)

    class Meta:
        model = HealthFacility
        fields = ["id", "name", "kind", "kind_label", "address", "town", "latitude", "longitude", "phone", "open_24h",
                  "hours", "services", "has_emergency_unit", "verified_on", "is_active", "updated_at"]
        read_only_fields = ["id", "updated_at"]

    def validate(self, attrs):
        lat, lng = attrs.get("latitude"), attrs.get("longitude")
        if (lat is None) != (lng is None):
            raise serializers.ValidationError({"latitude": "Enter both latitude and longitude, or neither."})
        if lat is not None and not (-90 <= lat <= 90 and -180 <= lng <= 180):
            raise serializers.ValidationError({"latitude": "These coordinates aren't valid."})
        return attrs


class FacilityListView(APIView):
    """Public: nearest facilities first when a location is given. Works for the offline cache too."""

    permission_classes = [AllowAny]
    throttle_classes = [PublicReadThrottle]

    def get(self, request):
        qs = HealthFacility.objects.filter(is_active=True)
        kind = request.query_params.get("kind")
        if kind:
            qs = qs.filter(kind=kind)
        if request.query_params.get("emergency"):
            qs = qs.filter(has_emergency_unit=True)
        data = FacilitySerializer(qs, many=True).data
        try:
            lat = float(request.query_params["lat"])
            lng = float(request.query_params["lng"])
        except (KeyError, ValueError):
            return Response(data)
        for item in data:
            if item["latitude"] is not None:
                item["distance_km"] = round(distance_km(lat, lng, float(item["latitude"]), float(item["longitude"])), 2)
            else:
                item["distance_km"] = None
        data.sort(key=lambda f: (f["distance_km"] is None, f["distance_km"] or 0))
        return Response(data)


class FacilityAdminListView(APIView):
    permission_classes = [IsAdminRole]

    def get(self, request):
        return Response(FacilitySerializer(HealthFacility.objects.all(), many=True).data)

    def post(self, request):
        serializer = FacilitySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        facility = serializer.save()
        record("admin.facility_created", request, target=facility)
        return Response(FacilitySerializer(facility).data, status=status.HTTP_201_CREATED)


class FacilityAdminDetailView(APIView):
    permission_classes = [IsAdminRole]

    def patch(self, request, pk):
        facility = get_object_or_404(HealthFacility, pk=pk)
        serializer = FacilitySerializer(facility, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        record("admin.facility_updated", request, target=facility)
        return Response(serializer.data)

    def delete(self, request, pk):
        facility = get_object_or_404(HealthFacility, pk=pk)
        record("admin.facility_deleted", request, target=facility, name=facility.name)
        facility.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
