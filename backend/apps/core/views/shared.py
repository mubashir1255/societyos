from django.core.exceptions import ValidationError
from django.http import Http404

from apps.core.registry import LABELS, REGISTRY
from apps.core.services import (
    require,
)

EXCLUDE_DISPLAY = {
    "id",
    "society",
    "updated_at",
    "token",
    "file",
    "photo",
    "logo",
    "attachment",
    "evidence",
    "identity",
    "password",
    "is_superuser",
    "is_staff",
    "grants",
    "denials",
}


READONLY_MODULES = {"audit", "approvals", "notifications", "ownership", "deliveries"}


def check(request, module, action="view"):
    if module not in REGISTRY:
        raise Http404()
    require(request.user, module, action)


def label(module):
    return LABELS.get(module, module.replace("_", " ").title())


def validate_upload(file):
    from apps.core.uploads import validate_document

    validate_document(file)
