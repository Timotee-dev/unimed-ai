from django.db.models import Count, Q

from apps.notifications.services import notify
from apps.professionals.models import HealthcareProfessional

from .models import Referral


def pick_professional():
    """Assign to the verified professional with the fewest open cases."""
    return (
        HealthcareProfessional.objects.filter(is_verified=True, accepting_cases=True, user__is_active=True)
        .annotate(open_cases=Count("cases", filter=Q(cases__status__in=Referral.OPEN_STATUSES)))
        .order_by("open_cases", "verified_at")
        .first()
    )


def assign(referral, professional=None):
    professional = professional or pick_professional()
    if professional is None:
        return referral
    referral.professional = professional
    referral.status = Referral.Status.ASSIGNED
    referral.save(update_fields=["professional", "status", "updated_at"])
    notify(professional.user, "case.assigned", "A new screening has been shared with you for review", link="/pro/cases/", email=True)
    return referral
