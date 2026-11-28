from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core import signing
from django.core.mail import send_mail
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

VERIFY_SALT = "unimed.email-verify"
VERIFY_MAX_AGE = 60 * 60 * 48


def make_verification_token(user):
    return signing.dumps({"uid": user.pk, "email": user.email}, salt=VERIFY_SALT)


def read_verification_token(token):
    return signing.loads(token, salt=VERIFY_SALT, max_age=VERIFY_MAX_AGE)


def send_verification_email(user):
    link = f"{settings.SITE_URL}/verify-email/?token={make_verification_token(user)}"
    body = (
        f"Hello {user.display_name},\n\n"
        "Thanks for creating a UNIMED AI account. Please confirm your email address by opening this link:\n\n"
        f"{link}\n\n"
        "The link expires in 48 hours. If you didn't create this account, you can ignore this email.\n\n"
        "UNIMED AI"
    )
    send_mail("Confirm your UNIMED AI email", body, settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=True)


def send_password_reset_email(user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    link = f"{settings.SITE_URL}/reset-password/?uid={uid}&token={token}"
    body = (
        f"Hello {user.display_name},\n\n"
        "Someone asked to reset the password for your UNIMED AI account. To choose a new password, open:\n\n"
        f"{link}\n\n"
        "If this wasn't you, ignore this email. Your password won't change.\n\n"
        "UNIMED AI"
    )
    send_mail("Reset your UNIMED AI password", body, settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=True)
