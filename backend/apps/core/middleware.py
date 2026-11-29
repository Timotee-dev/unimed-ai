class SecurityHeadersMiddleware:
    """Adds a Content Security Policy and a few extra headers to every response."""

    CSP = (
        "default-src 'self'; "
        "script-src 'self'; "
        # Style attributes are allowed (the interface sets widths and colours inline); style sheets must be our own.
        "style-src 'self' 'unsafe-inline'; "
        "style-src-elem 'self'; "
        "style-src-attr 'unsafe-inline'; "
        "font-src 'self'; "
        "img-src 'self' data:; "
        "connect-src 'self'; "
        "frame-ancestors 'none'; "
        "base-uri 'self'; "
        "form-action 'self'"
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if not request.path.startswith("/django-admin/"):
            response.setdefault("Content-Security-Policy", self.CSP)
        response.setdefault("Permissions-Policy", "camera=(), microphone=(self), geolocation=(self), payment=(), usb=()")
        if request.path.startswith("/api/"):
            response.setdefault("Cache-Control", "no-store")
        return response
