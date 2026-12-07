"""Mobile endpoints share web permission and tenant boundaries."""

from .schema import (
    extend_schema,
    SocietyResponse,
    BillingResponse,
    PassLookupRequest,
    PassResponse,
    AvailabilityResponse,
)
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.core.scope import scoped
from apps.core.services import require


def tenant(request):
    request.society = request.user.society
    if not request.society or not request.society.active:
        raise PermissionDenied("An active society is required.")
    return request.society


@extend_schema(responses=SocietyResponse)
@api_view(["GET"])
def society(request):
    s = tenant(request)
    return Response(
        {
            "id": str(s.pk),
            "name": s.name,
            "brand_color": s.brand_color,
            "contact": s.contact,
            "plan": s.plan,
        }
    )


@extend_schema(responses=BillingResponse)
@api_view(["GET"])
def billing(request):
    tenant(request)
    require(request.user, "invoices", "view")
    invoices = (
        scoped(request, "invoices")
        .exclude(status__in=["draft", "cancelled"])
        .prefetch_related("items", "payments")
    )
    from decimal import Decimal

    return Response(
        {
            "outstanding": str(sum((i.outstanding for i in invoices), Decimal("0"))),
            "invoice_count": invoices.count(),
        }
    )


@extend_schema(request=PassLookupRequest, responses=dict)
@api_view(["POST"])
def pass_lookup(request):
    tenant(request)
    require(request.user, "visitors", "gate")
    visitor = get_object_or_404(
        scoped(request, "visitors"), token=request.data.get("token", "")
    )
    from .views import make_view

    serializer = make_view("visitors").serializer_class(
        visitor, context={"request": request}
    )
    return Response(serializer.data)


@extend_schema(responses=AvailabilityResponse)
@api_view(["GET"])
def availability(request, pk):
    tenant(request)
    require(request.user, "facilities", "view")
    facility = get_object_or_404(scoped(request, "facilities"), pk=pk)
    from apps.facilities.models import Booking, Blackout

    blocks = []
    for model in [Booking, Blackout]:
        qs = model.objects.filter(
            society=request.society, facility=facility, ends__gt=timezone.now()
        ).order_by("starts")
        if model == Booking:
            qs = qs.filter(status__in=["pending", "approved", "blocked"])
        blocks += [
            {
                "starts": x.starts.isoformat(),
                "ends": x.ends.isoformat(),
                "kind": "booking" if model == Booking else "blackout",
            }
            for x in qs[:100]
        ]
    return Response(
        {
            "facility": str(facility.pk),
            "opens": str(facility.opens),
            "closes": str(facility.closes),
            "max_duration_minutes": facility.max_duration_minutes,
            "cancellation_hours": facility.cancellation_hours,
            "unavailable": blocks,
        }
    )


@extend_schema(responses=PassResponse)
@api_view(["GET"])
def pass_detail(request, pk):
    tenant(request)
    require(request.user, "visitors", "view")
    visitor = get_object_or_404(scoped(request, "visitors"), pk=pk)
    return Response(
        {
            "id": str(visitor.pk),
            "token": visitor.token,
            "status": visitor.status,
            "expires": visitor.expires.isoformat(),
            "qr_url": "/api/v1/passes/" + str(visitor.pk) + "/qr/",
        }
    )


@extend_schema(responses={200: {"type": "string", "format": "binary"}})
@api_view(["GET"])
def document_download(request, pk):
    tenant(request)
    from apps.core.views.documents import download

    return download(request, pk)


@extend_schema(responses={200: {"type": "string", "format": "binary"}})
@api_view(["GET"])
def record_media(request, module, pk, field):
    tenant(request)
    from apps.core.views.documents import media

    return media(request, module, pk, field)


@extend_schema(responses={200: {"type": "string"}})
@api_view(["GET"])
def pass_qr(request, pk):
    tenant(request)
    from apps.core.views.security import qr

    return qr(request, pk)
