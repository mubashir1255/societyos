"""Serve the statically exported Next.js frontend from Django (no Node.js).

Used on hosts such as PythonAnywhere. The Next.js API proxy (route.ts) is not
part of that build, so these middleware classes take over its duties:

* ApiPathMiddleware: the proxy always called Django with a trailing slash.
* SpaRedirectMiddleware: turns Django's redirects from /api/* into the JSON
  {"redirect": "/path"} the frontend expects (it uses fetch(), which would
  otherwise silently follow them), using the proxy's exact path rules.
* EdgeMiddleware: trusts the hosting front end for HTTPS and the client IP.
* SecurityHeadersMiddleware: the headers next.config.ts sends under Node.

spa() returns the exported page for every non-API path; the client router reads
the real URL. WhiteNoise serves /_next/* and the other exported files.
"""

import json
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse

CSP = (
    "default-src 'self'; script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; "
    "connect-src 'self'; object-src 'none'; base-uri 'self'; "
    "frame-ancestors 'none'; form-action 'self'"
)


class ApiPathMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path_info.startswith("/api/") and not request.path_info.endswith("/"):
            request.path_info += "/"
            request.path += "/"
        return self.get_response(request)


def _client_redirect(location):
    dest = urlsplit(location)
    # Only same-site redirects (relative, or to our own host) are passed on.
    if dest.netloc and dest.netloc not in settings.ALLOWED_HOSTS:
        return None
    path = dest.path
    if path.startswith("/api/ui/"):
        path = path[len("/api/ui") :]
    redirect = path + ("?" + dest.query if dest.query else "")
    if path.startswith("/login/"):
        nxt = parse_qs(dest.query).get("next", ["/"])[0]
        if nxt.startswith("/api/ui/"):
            nxt = nxt[len("/api/ui") :]
        if not nxt.startswith("/") or nxt.startswith("//"):
            nxt = "/"
        redirect = "/login/?next=" + quote(nxt, safe="")
    return redirect


class SpaRedirectMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if (
            request.path_info.startswith("/api/")
            and 300 <= response.status_code < 400
            and response.has_header("Location")
        ):
            redirect = _client_redirect(response["Location"])
            if redirect is None:
                out = HttpResponse(
                    json.dumps({"detail": "Invalid redirect."}),
                    status=502,
                    content_type="application/json",
                )
            else:
                out = HttpResponse(
                    json.dumps({"redirect": redirect}), content_type="application/json"
                )
            for cookie in response.cookies.values():
                out.cookies[cookie.key] = cookie
            return out
        return response


class EdgeMiddleware:
    """Trust the host's front end: every request reaching Django came over HTTPS
    (the host forces it) and the client address is in X-Real-IP."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if settings.EDGE_FORCES_HTTPS:
            request.META["HTTP_X_FORWARDED_PROTO"] = "https"
        ip = request.META.get("HTTP_X_REAL_IP", "")
        if settings.EDGE_REAL_IP_HEADER and ip:
            request.META["REMOTE_ADDR"] = ip
        return self.get_response(request)


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault("Content-Security-Policy", CSP)
        response.setdefault(
            "Permissions-Policy", "camera=(self), microphone=(), geolocation=()"
        )
        return response


def _root():
    return Path(settings.SPA_ROOT)


def spa(request, path=""):
    root = _root()
    name = path.rsplit("/", 1)[-1]
    # Client-side navigation fetches the page's RSC data (index.txt, __next.*.txt)
    # next to the URL. Every path renders the same page, so serve the root copy.
    if name.endswith(".txt") and (name == "index.txt" or name.startswith("__next.")):
        target = root / name
        if target.is_file():
            return FileResponse(open(target, "rb"), content_type="text/x-component")
        raise Http404()
    if "." in name:  # a missing asset, not an app route
        raise Http404()
    response = FileResponse(open(root / "index.html", "rb"), content_type="text/html")
    return response
