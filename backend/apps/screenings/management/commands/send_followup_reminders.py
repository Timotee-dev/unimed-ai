from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.notifications.services import notify
from apps.screenings.models import FollowUp


class Command(BaseCommand):
    help = "Send 'How are you feeling now?' reminders for check-ins that are due. Run every hour (e.g. a Render cron job)."

    def handle(self, *args, **options):
        due = FollowUp.objects.filter(answered_at__isnull=True, reminded_at__isnull=True, due_at__lte=timezone.now()).select_related("session__user")
        sent = 0
        for f in due:
            notify(f.session.user, "follow_up.due", "How are you feeling now?", body="Tell us how you're doing since your last screening.",
                   link=f"/app/screening/result/?id={f.session.public_id}", email=True)
            f.reminded_at = timezone.now()
            f.save(update_fields=["reminded_at"])
            sent += 1
        self.stdout.write(self.style.SUCCESS(f"Sent {sent} follow-up reminder(s)."))
