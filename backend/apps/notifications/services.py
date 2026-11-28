import logging

from django.conf import settings
from django.core.mail import send_mail

from .models import Notification

logger = logging.getLogger(__name__)


def notify(user, kind, title, body="", link="", email=False):
    """Create an in-app notification and optionally send the same message by email."""
    note = Notification.objects.create(user=user, kind=kind, title=title, body=body, link=link)
    if email:
        # Emails never contain medical details, only a prompt to sign in.
        text = f"Hello {user.display_name},\n\n{title}\n\nSign in to UNIMED AI to see the details: {settings.SITE_URL}{link or '/app/'}\n\nUNIMED AI"
        try:
            send_mail(title, text, settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=False)
        except Exception:
            logger.exception("Could not send notification email to user %s", user.pk)
    return note
