"""Lets the Android app (which loads its pages from https://localhost) call the API.

Only /api/ is opened up, only to the origins in CORS_ALLOWED_ORIGINS, and without
cookies: the app signs in with a token in the Authorization header.
"""
from django.conf import settings
from django.http import HttpResponse

ALLOW_HEADERS = "Accept, Authorization, Content-Type"
ALLOW_METHODS = "GET, POST, PUT, PATCH, DELETE, OPTIONS"


class ApiCorsMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        origin = request.headers.get("Origin")
        allowed = origin and request.path.startswith("/api/") and origin in settings.CORS_ALLOWED_ORIGINS
        if allowed and request.method == "OPTIONS" and "Access-Control-Request-Method" in request.headers:
            response = HttpResponse(status=204)
            response["Access-Control-Allow-Methods"] = ALLOW_METHODS
            response["Access-Control-Allow-Headers"] = ALLOW_HEADERS
            response["Access-Control-Max-Age"] = "86400"
        else:
            response = self.get_response(request)
        if allowed:
            response["Access-Control-Allow-Origin"] = origin
            response["Vary"] = ", ".join(filter(None, [response.get("Vary"), "Origin"]))
        return response
