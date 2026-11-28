from rest_framework.permissions import BasePermission


class IsPatient(BasePermission):
    message = "This action is only available to patient accounts."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.role == "patient")


class IsVerifiedProfessional(BasePermission):
    message = "Your professional account has not been verified yet."

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated and user.role == "professional"):
            return False
        profile = getattr(user, "professional_profile", None)
        return bool(profile and profile.is_verified)


class IsAdminRole(BasePermission):
    message = "Administrator access is required."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.role == "admin")


class IsEmailVerified(BasePermission):
    message = "Please verify your email address first."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.email_verified)
