import re

from .permissions import allowed
from .registry import ICONS, LABELS, REGISTRY


def navigation(request):
    color = getattr(getattr(request, "society", None), "brand_color", "#087f73")
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        color = "#087f73"
    return {
        "brand_color": color,
        "app_links": [
            {"key": k, "label": LABELS.get(k, k.title()), "icon": ICONS[k]}
            for k in REGISTRY
            if allowed(request.user, k)
        ],
        "is_admin": request.user.is_authenticated
        and request.user.role == "society_admin",
    }
