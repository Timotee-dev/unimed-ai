from django.conf import settings
from django.contrib.auth import authenticate, login, logout, password_validation, update_session_auth_hash
from django.contrib.auth.tokens import default_token_generator
from django.core import signing
from django.db import transaction
from django.utils import timezone
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from django.views.decorators.csrf import ensure_csrf_cookie
from django.utils.decorators import method_decorator
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.audit.services import record
from apps.core.utils import client_ip
from apps.users.models import ConsentRecord, UserProfile

from . import emails
from .models import User
from .serializers import (
    LoginSerializer,
    PasswordChangeSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    RegisterSerializer,
    UserSerializer,
)


class AuthThrottleMixin:
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"


@method_decorator(ensure_csrf_cookie, name="get")
class CsrfView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"ok": True})


class RegisterView(AuthThrottleMixin, APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        ip = client_ip(request)

        with transaction.atomic():
            user = User.objects.create_user(
                email=data["email"],
                password=data["password"],
                first_name=data["first_name"].strip(),
                last_name=data["last_name"].strip(),
            )
            UserProfile.objects.create(user=user)
            for kind in (ConsentRecord.Kind.TERMS, ConsentRecord.Kind.DATA_PROCESSING):
                ConsentRecord.objects.create(user=user, kind=kind, version=settings.CONSENT_VERSION, granted=True, ip_address=ip)

        emails.send_verification_email(user)
        payload = {"user": UserSerializer(user).data}
        if data["client"] == "mobile":
            # The app can't use the session cookie, so it gets a token instead.
            payload["token"] = Token.objects.create(user=user).key
        else:
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        record("auth.register", request, actor=user, target=user, client=data["client"])
        return Response(payload, status=status.HTTP_201_CREATED)


class LoginView(AuthThrottleMixin, APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].strip().lower()
        user = authenticate(request, username=email, password=serializer.validated_data["password"])
        if user is None:
            record("auth.login_failed", request, actor=None, email=email)
            return Response({"error": {"status": 400, "message": "Email or password is incorrect.", "fields": {}}}, status=400)

        payload = {"user": UserSerializer(user).data}
        if serializer.validated_data["client"] == "mobile":
            token, _ = Token.objects.get_or_create(user=user)
            payload["token"] = token.key
        else:
            login(request, user)
        record("auth.login", request, actor=user, client=serializer.validated_data["client"])
        return Response(payload)


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        record("auth.logout", request)
        if request.auth is not None:
            Token.objects.filter(user=request.user).delete()
        logout(request)
        return Response({"ok": True})


class VerifyEmailView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        token = request.data.get("token", "")
        try:
            data = emails.read_verification_token(token)
        except signing.SignatureExpired:
            return Response({"error": {"status": 400, "message": "This link has expired. Request a new one from your profile.", "fields": {}}}, status=400)
        except signing.BadSignature:
            return Response({"error": {"status": 400, "message": "This verification link isn't valid.", "fields": {}}}, status=400)

        user = User.objects.filter(pk=data.get("uid"), email=data.get("email")).first()
        if user is None:
            return Response({"error": {"status": 400, "message": "This verification link isn't valid.", "fields": {}}}, status=400)
        if not user.email_verified:
            user.email_verified = True
            user.email_verified_at = timezone.now()
            user.save(update_fields=["email_verified", "email_verified_at"])
            record("auth.email_verified", request, actor=user)
        return Response({"ok": True})


class ResendVerificationView(AuthThrottleMixin, APIView):
    def post(self, request):
        if not request.user.email_verified:
            emails.send_verification_email(request.user)
        return Response({"ok": True})


class PasswordResetRequestView(AuthThrottleMixin, APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = User.objects.filter(email__iexact=serializer.validated_data["email"], is_active=True).first()
        if user:
            emails.send_password_reset_email(user)
            record("auth.password_reset_requested", request, actor=user)
        # Same response either way so the endpoint can't be used to check which emails exist.
        return Response({"ok": True, "message": "If that email has an account, a reset link is on its way."})


class PasswordResetConfirmView(AuthThrottleMixin, APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            user = User.objects.get(pk=force_str(urlsafe_base64_decode(data["uid"])))
        except (User.DoesNotExist, ValueError, TypeError, OverflowError):
            user = None
        if user is None or not default_token_generator.check_token(user, data["token"]):
            return Response({"error": {"status": 400, "message": "This reset link is invalid or has expired.", "fields": {}}}, status=400)

        password_validation.validate_password(data["new_password"], user)
        user.set_password(data["new_password"])
        user.save(update_fields=["password"])
        Token.objects.filter(user=user).delete()  # sign the app out everywhere too
        Token.objects.filter(user=user).delete()
        record("auth.password_reset", request, actor=user)
        return Response({"ok": True})


class PasswordChangeView(AuthThrottleMixin, APIView):
    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = request.user
        if not user.check_password(serializer.validated_data["current_password"]):
            return Response({"error": {"status": 400, "message": "Your current password is incorrect.", "fields": {"current_password": ["Incorrect password."]}}}, status=400)
        password_validation.validate_password(serializer.validated_data["new_password"], user)
        user.set_password(serializer.validated_data["new_password"])
        user.save(update_fields=["password"])
        update_session_auth_hash(request, user)
        record("auth.password_changed", request)
        return Response({"ok": True})
