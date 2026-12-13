import secrets

from django.conf import settings
from django.db import models
from django.utils import timezone

# No 0/O or 1/I, so a reference read out over the phone can't be misheard.
REF_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def new_reference():
    return "WS-" + "".join(secrets.choice(REF_ALPHABET) for _ in range(6))


class Workshop(models.Model):
    """A paid, hands-on first-aid session run by a trainer."""

    title = models.CharField(max_length=120, default="First-aid workshop")
    starts_at = models.DateTimeField()
    duration_minutes = models.PositiveSmallIntegerField(default=120)
    venue = models.CharField(max_length=150)
    topics = models.CharField(max_length=255, default="CPR, choking, bleeding, burns and the recovery position")
    capacity = models.PositiveSmallIntegerField(default=25)
    price = models.PositiveIntegerField(default=3000, help_text="Price per place, in naira")
    trainer = models.CharField(max_length=120, blank=True, help_text="Shown on certificates")
    is_published = models.BooleanField(default=True, help_text="Show on the public Workshops page")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["starts_at"]

    def __str__(self):
        return f"{self.title}, {timezone.localtime(self.starts_at):%d %b %Y}"

    @property
    def seats_taken(self):
        return self.bookings.exclude(status=Booking.Status.CANCELLED).count()

    @property
    def seats_left(self):
        return max(self.capacity - self.seats_taken, 0)

    @property
    def is_upcoming(self):
        return self.starts_at > timezone.now()


class Booking(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Awaiting payment"
        PAID = "paid", "Paid"
        ATTENDED = "attended", "Attended"
        CANCELLED = "cancelled", "Cancelled"

    class Method(models.TextChoices):
        NONE = "", "Not paid yet"
        CASH = "cash", "Cash"
        TRANSFER = "transfer", "Bank transfer"
        CARD = "card", "Card"

    workshop = models.ForeignKey(Workshop, on_delete=models.PROTECT, related_name="bookings")
    reference = models.CharField(max_length=12, unique=True, default=new_reference, editable=False)
    full_name = models.CharField(max_length=120)
    phone = models.CharField(max_length=20, db_index=True)
    email = models.EmailField(blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="workshop_bookings")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING, db_index=True)
    payment_method = models.CharField(max_length=10, choices=Method.choices, blank=True, default="")
    amount_paid = models.PositiveIntegerField(default=0)
    paid_at = models.DateTimeField(null=True, blank=True)
    note = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.reference} {self.full_name}"

    @property
    def certificate_number(self):
        return f"UAI-{timezone.localtime(self.workshop.starts_at):%Y}-{self.reference[3:]}"
