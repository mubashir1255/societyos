from apps.core.ui import respond
import io

from django.contrib.auth.decorators import login_required
from django.conf import settings
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.core.scope import scoped

from .shared import check


@login_required
def qr(request, pk):
    check(request, "visitors")
    visitor = get_object_or_404(scoped(request, "visitors"), pk=pk)
    import qrcode
    import qrcode.image.svg

    image = qrcode.make(
        settings.PUBLIC_ORIGIN.rstrip("/") + "/gate/?token=" + visitor.token,
        image_factory=qrcode.image.svg.SvgPathImage,
    )
    out = io.BytesIO()
    image.save(out)
    return HttpResponse(out.getvalue(), content_type="image/svg+xml")


@login_required
def gate(request):
    check(request, "visitors", "gate")
    token = request.GET.get("token", "").strip()
    visitors = scoped(request, "visitors")
    found = visitors.filter(token=token).first() if token else None
    return respond(
        request,
        "gate",
        {
            "found": found,
            "expected": visitors.filter(
                status="approved", expires__gt=timezone.now()
            ).order_by("valid_from")[:20],
            "inside": visitors.filter(status="inside")[:20],
            "token": token,
        },
    )
