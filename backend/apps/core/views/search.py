from apps.core.ui import respond
from django.contrib.auth.decorators import login_required
from django.db.models import Q


from apps.core.permissions import allowed
from apps.core.registry import REGISTRY
from apps.core.scope import scoped

from .shared import EXCLUDE_DISPLAY


@login_required
def search(request):
    query = request.GET.get("q", "").strip()[:100]
    results = []
    if query:
        for module in REGISTRY:
            if not allowed(request.user, module):
                continue
            filters = Q()
            for f in REGISTRY[module]._meta.fields:
                if (
                    f.get_internal_type() in {"CharField", "TextField", "EmailField"}
                    and f.name not in EXCLUDE_DISPLAY
                ):
                    filters |= Q(**{f.name + "__icontains": query})
            for obj in scoped(request, module).filter(filters)[:5]:
                results.append({"module": module, "object": obj})
    return respond(request, "search", {"query": query, "results": results})
