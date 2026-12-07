import ipaddress, secrets
from django.conf import settings
from django.http import JsonResponse
from .request_context import request_ip


class ProxyBoundaryMiddleware:
    """Production backend accepts only the configured internal Next.js proxy."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        supplied = request.META.get("HTTP_X_SOCIETYOS_PROXY_KEY", "")
        trusted = bool(settings.PROXY_SECRET) and secrets.compare_digest(
            supplied, settings.PROXY_SECRET
        )
        if settings.REQUIRE_PROXY and not trusted and request.path != "/api/health/":
            return JsonResponse(
                {"detail": "Direct backend access is disabled."}, status=403
            )
        if not trusted:
            request.META.pop("HTTP_X_FORWARDED_PROTO", None)
        if trusted:
            try:
                request.META["REMOTE_ADDR"] = str(
                    ipaddress.ip_address(request.META.get("HTTP_X_REAL_IP", ""))
                )
            except ValueError:
                pass
        try:
            if (
                int(request.META.get("CONTENT_LENGTH") or 0)
                > settings.DATA_UPLOAD_MAX_MEMORY_SIZE
            ):
                return JsonResponse({"detail": "Request exceeds 8 MB."}, status=413)
        except ValueError:
            return JsonResponse({"detail": "Invalid request length."}, status=400)
        return self.get_response(request)


class TenantMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.society = (
            request.user.society if request.user.is_authenticated else None
        )
        if (
            request.society
            and not request.society.active
            and request.path
            not in {"/api/ui/logout/", "/api/v1/auth/logout/", "/api/ui/session/"}
        ):
            return JsonResponse(
                {
                    "detail": "Your society is suspended. Contact the platform administrator."
                },
                status=403,
            )
        token = request_ip.set(request.META.get("REMOTE_ADDR") or None)
        try:
            return self.get_response(request)
        finally:
            request_ip.reset(token)


class PrivateResponseMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response["Cache-Control"] = "private, no-store"
        response["X-Content-Type-Options"] = "nosniff"
        response["Referrer-Policy"] = "same-origin"
        response["X-Frame-Options"] = "DENY"
        return response
