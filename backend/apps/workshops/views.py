import csv
import re

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.audit.services import record
from apps.core.permissions import IsAdminRole
from apps.medical_guidelines.views import PublicReadThrottle

from .models import Booking, Workshop

DEFAULT_PAYMENT = ("Pay in cash at the start of the workshop, or by bank transfer when the team calls to confirm "
                   "your place. Keep your booking reference.")


def fail(code, message):
    """An error in the API's usual shape, so the pages show the message."""
    return Response({"error": {"status": code, "message": message, "fields": {}}}, status=code)


def payment_instructions():
    return getattr(settings, "WORKSHOP_PAYMENT_INSTRUCTIONS", "") or DEFAULT_PAYMENT


def normalise_phone(value):
    """Accept 0803..., 803..., +234803... or 234803...; store as 0803... (11 digits)."""
    digits = re.sub(r"\D", "", value or "")
    if digits.startswith("234") and len(digits) == 13:
        digits = "0" + digits[3:]
    elif len(digits) == 10 and not digits.startswith("0"):
        digits = "0" + digits
    if not re.fullmatch(r"0[789][01]\d{8}", digits):
        raise serializers.ValidationError("Enter a Nigerian mobile number, for example 0803 123 4567.")
    return digits


class WorkshopSerializer(serializers.ModelSerializer):
    seats_left = serializers.IntegerField(read_only=True)
    seats_taken = serializers.IntegerField(read_only=True)

    class Meta:
        model = Workshop
        fields = ["id", "title", "starts_at", "duration_minutes", "venue", "topics", "capacity", "price", "trainer",
                  "is_published", "seats_left", "seats_taken"]
        read_only_fields = ["id"]


class PublicWorkshopSerializer(WorkshopSerializer):
    class Meta(WorkshopSerializer.Meta):
        fields = ["id", "title", "starts_at", "duration_minutes", "venue", "topics", "price", "seats_left"]


class BookingRequestSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=120)
    phone = serializers.CharField(max_length=20)
    email = serializers.EmailField(required=False, allow_blank=True)
    website = serializers.CharField(required=False, allow_blank=True)  # honeypot: people leave it empty

    def validate_full_name(self, value):
        value = " ".join(value.split())
        if len(value) < 3:
            raise serializers.ValidationError("Enter your full name as it should appear on the certificate.")
        return value

    def validate_phone(self, value):
        return normalise_phone(value)


class BookingSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    workshop = PublicWorkshopSerializer(read_only=True)
    certificate_number = serializers.CharField(read_only=True)

    class Meta:
        model = Booking
        fields = ["reference", "full_name", "status", "status_label", "workshop", "amount_paid", "certificate_number", "created_at"]


class AdminBookingSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Booking
        fields = ["id", "reference", "full_name", "phone", "email", "status", "status_label", "payment_method",
                  "amount_paid", "paid_at", "note", "created_at"]
        read_only_fields = ["id", "reference", "full_name", "phone", "email", "paid_at", "created_at"]



class WorkshopListView(APIView):
    """Public: upcoming workshops that are open for booking."""

    permission_classes = [AllowAny]
    throttle_classes = [PublicReadThrottle]

    def get(self, request):
        qs = Workshop.objects.filter(is_published=True, starts_at__gt=timezone.now())
        return Response({"workshops": PublicWorkshopSerializer(qs, many=True).data, "payment_instructions": payment_instructions()})


class BookView(APIView):
    """Public: reserve a place. Payment is taken at the workshop or by transfer, then marked by an admin."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "booking"

    def post(self, request, pk):
        serializer = BookingRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if data.pop("website", ""):
            return Response({"detail": "Booked."}, status=status.HTTP_201_CREATED)
        with transaction.atomic():
            workshop = get_object_or_404(Workshop.objects.select_for_update(), pk=pk, is_published=True)
            if not workshop.is_upcoming:
                return fail(400, "This workshop has already taken place.")
            if workshop.seats_left <= 0:
                return fail(400, "This workshop is full. Please choose another date.")
            existing = workshop.bookings.exclude(status=Booking.Status.CANCELLED).filter(phone=data["phone"]).first()
            if existing:
                return fail(400, f"This phone number already has a place on this workshop (reference {existing.reference}).")
            user = request.user if request.user.is_authenticated else None
            booking = Booking.objects.create(workshop=workshop, user=user, full_name=data["full_name"], phone=data["phone"],
                                             email=data.get("email") or (user.email if user else ""))
        if booking.email:
            when = timezone.localtime(workshop.starts_at)
            body = (f"Hello {booking.full_name},\n\nYour place is reserved.\n\n"
                    f"Workshop: {workshop.title}\nDate: {when:%A %d %B %Y, %I:%M %p}\nVenue: {workshop.venue}\n"
                    f"Price: N{workshop.price:,}\nBooking reference: {booking.reference}\n\n{payment_instructions()}\n\n"
                    f"Check your booking any time at {settings.SITE_URL}/workshops/\n\nUNIMED AI")
            send_mail(f"Your UNIMED AI workshop place ({booking.reference})", body, settings.DEFAULT_FROM_EMAIL, [booking.email], fail_silently=True)
        return Response({**BookingSerializer(booking).data, "payment_instructions": payment_instructions()}, status=status.HTTP_201_CREATED)


def find_booking(request):
    ref = (request.query_params.get("ref") or "").strip().upper()
    if ref and not ref.startswith("WS-"):
        ref = "WS-" + ref
    booking = Booking.objects.select_related("workshop").filter(reference=ref).first()
    if booking is None:
        return None
    if getattr(request.user, "role", None) == "admin":
        return booking
    try:
        phone = normalise_phone(request.query_params.get("phone", ""))
    except serializers.ValidationError:
        return None
    return booking if booking.phone == phone else None


class BookingLookupView(APIView):
    """Public: check a booking with its reference and the phone number used to book."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "booking_lookup"

    def get(self, request):
        booking = find_booking(request)
        if booking is None:
            return fail(404, "We couldn't find a booking with that reference and phone number.")
        return Response({**BookingSerializer(booking).data, "payment_instructions": payment_instructions()})


class CertificateView(APIView):
    """Certificate of attendance, only once the admin has marked the person as attended."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "booking_lookup"

    def get(self, request):
        booking = find_booking(request)
        if booking is None:
            return fail(404, "We couldn't find a booking with that reference and phone number.")
        if booking.status != Booking.Status.ATTENDED:
            return fail(403, "The certificate is available once the trainer has recorded your attendance.")
        w = booking.workshop
        return Response({"full_name": booking.full_name, "certificate_number": booking.certificate_number, "title": w.title,
                         "topics": w.topics, "starts_at": w.starts_at, "duration_minutes": w.duration_minutes, "venue": w.venue,
                         "trainer": w.trainer})


# ---------- admin ----------

class AdminWorkshopListView(APIView):
    permission_classes = [IsAdminRole]

    def get(self, request):
        data = []
        for w in Workshop.objects.prefetch_related("bookings").order_by("-starts_at"):
            item = WorkshopSerializer(w).data
            bookings = list(w.bookings.all())
            item["paid"] = sum(1 for b in bookings if b.status in (Booking.Status.PAID, Booking.Status.ATTENDED))
            item["attended"] = sum(1 for b in bookings if b.status == Booking.Status.ATTENDED)
            item["money_received"] = sum(b.amount_paid for b in bookings if b.status != Booking.Status.CANCELLED)
            data.append(item)
        return Response(data)

    def post(self, request):
        serializer = WorkshopSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        workshop = serializer.save()
        record("admin.workshop_created", request, target=workshop)
        return Response(WorkshopSerializer(workshop).data, status=status.HTTP_201_CREATED)


class AdminWorkshopDetailView(APIView):
    permission_classes = [IsAdminRole]

    def patch(self, request, pk):
        workshop = get_object_or_404(Workshop, pk=pk)
        serializer = WorkshopSerializer(workshop, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        record("admin.workshop_updated", request, target=workshop)
        return Response(serializer.data)

    def delete(self, request, pk):
        workshop = get_object_or_404(Workshop, pk=pk)
        if workshop.bookings.exists():
            return fail(400, "This workshop has bookings. Untick 'Show on the Workshops page' to hide it instead.")
        record("admin.workshop_deleted", request, target=workshop, title=str(workshop))
        workshop.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class AdminBookingListView(APIView):
    permission_classes = [IsAdminRole]

    def get(self, request, pk):
        workshop = get_object_or_404(Workshop, pk=pk)
        bookings = workshop.bookings.all()
        if request.query_params.get("export") == "csv":
            response = HttpResponse(content_type="text/csv")
            response["Content-Disposition"] = f'attachment; filename="workshop-{workshop.pk}-bookings.csv"'
            writer = csv.writer(response)
            writer.writerow(["Reference", "Name", "Phone", "Email", "Status", "Payment method", "Amount paid (NGN)", "Booked on"])
            for b in bookings:
                writer.writerow([b.reference, b.full_name, b.phone, b.email, b.get_status_display(), b.get_payment_method_display(),
                                 b.amount_paid, timezone.localtime(b.created_at).strftime("%Y-%m-%d %H:%M")])
            record("admin.workshop_bookings_exported", request, target=workshop)
            return response
        return Response(AdminBookingSerializer(bookings, many=True).data)


class AdminBookingDetailView(APIView):
    permission_classes = [IsAdminRole]

    def patch(self, request, pk):
        booking = get_object_or_404(Booking.objects.select_related("workshop"), pk=pk)
        serializer = AdminBookingSerializer(booking, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        new_status = serializer.validated_data.get("status", booking.status)
        if new_status in (Booking.Status.PAID, Booking.Status.ATTENDED):
            if "amount_paid" not in serializer.validated_data and booking.amount_paid == 0:
                serializer.validated_data["amount_paid"] = booking.workshop.price
            if not serializer.validated_data.get("payment_method", booking.payment_method):
                serializer.validated_data["payment_method"] = Booking.Method.CASH
            if booking.paid_at is None:
                booking.paid_at = timezone.now()
        serializer.save()
        record("admin.workshop_booking_updated", request, target=booking, status=booking.status)
        return Response(AdminBookingSerializer(booking).data)
