from django.http import JsonResponse
from django.db import connection
from django.views.decorators.http import require_GET
from .ui import respond


def csrf_failure(request, reason=""):
    return JsonResponse(
        {"detail": "Security token or origin check failed. Refresh and try again."},
        status=403,
    )


def bad_request(request, exception=None):
    return JsonResponse({"detail": "Invalid request."}, status=400)


def forbidden(request, exception=None):
    return JsonResponse(
        {"detail": "You do not have permission for this action."}, status=403
    )


def not_found(request, exception=None):
    return JsonResponse({"detail": "Record or endpoint not found."}, status=404)


def server_error(request):
    return JsonResponse(
        {"detail": "Unexpected error. Contact your administrator."}, status=500
    )


@require_GET
def session(request):
    return respond(request, "session")


@require_GET
def health(request):
    try:
        with connection.cursor() as c:
            c.execute("SELECT 1")
        return JsonResponse({"status": "ok"})
    except Exception:
        return JsonResponse({"status": "unavailable"}, status=503)


from django.contrib.auth.decorators import login_required


@login_required
def api_docs(request):
    return respond(request, "api_docs", {"title": "API reference"})
