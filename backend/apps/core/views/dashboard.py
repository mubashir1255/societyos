from apps.core.ui import respond
from datetime import datetime, time
from decimal import Decimal

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q, Sum
from django.shortcuts import redirect
from django.utils import timezone

from apps.billing.models import Payment
from apps.core.permissions import RESIDENT_ROLES, allowed
from apps.core.registry import REGISTRY
from apps.core.scope import scoped
from apps.properties.models import Property
from apps.visitors.models import Visitor


@login_required
def dashboard(request):
    if request.user.role == "platform_admin":
        return redirect("/platform/")
    if request.user.role == "guard":
        return redirect("/gate/")
    if not request.society:
        raise PermissionDenied("No society assigned.")
    invoices = (
        list(
            scoped(request, "invoices")
            .exclude(status__in=["cancelled", "draft"])
            .prefetch_related("items", "payments")
        )
        if allowed(request.user, "invoices")
        else []
    )
    payments = (
        scoped(request, "payments").filter(reversed=False)
        if allowed(request.user, "payments")
        else Payment.objects.none()
    )
    complaints = (
        scoped(request, "complaints")
        if allowed(request.user, "complaints")
        else REGISTRY["complaints"].objects.none()
    )
    visitors = (
        scoped(request, "visitors")
        if allowed(request.user, "visitors")
        else Visitor.objects.none()
    )
    props = (
        scoped(request, "properties")
        if allowed(request.user, "properties")
        else Property.objects.none()
    )
    outstanding = sum((i.outstanding for i in invoices), Decimal("0"))
    current = timezone.localdate()
    month_start = timezone.make_aware(
        datetime.combine(current.replace(day=1), time.min)
    )
    next_index = current.year * 12 + current.month
    next_start = timezone.make_aware(
        datetime.combine(
            current.replace(year=next_index // 12, month=next_index % 12 + 1, day=1),
            time.min,
        )
    )
    collected = (
        payments.filter(
            created_at__gte=month_start, created_at__lt=next_start
        ).aggregate(total=Sum("amount"))["total"]
        or 0
    )
    trend = []
    for offset in range(5, -1, -1):
        current = timezone.localdate()
        month_index = current.year * 12 + current.month - 1 - offset
        d = current.replace(year=month_index // 12, month=month_index % 12 + 1, day=1)
        start = timezone.make_aware(datetime.combine(d, time.min))
        next_month = month_index + 1
        end = timezone.make_aware(
            datetime.combine(
                d.replace(year=next_month // 12, month=next_month % 12 + 1), time.min
            )
        )
        total = (
            payments.filter(created_at__gte=start, created_at__lt=end).aggregate(
                total=Sum("amount")
            )["total"]
            or 0
        )
        trend.append(
            {"label": d.strftime("%b"), "value": str(total), "height": float(total)}
        )
    maximum = max([t["height"] for t in trend] + [1])
    for t in trend:
        t["height"] = max(2, round(100 * t["height"] / maximum))
    cards = [
        (
            "Outstanding dues",
            "PKR " + format(outstanding, ",.0f"),
            "Across issued invoices",
        ),
        (
            "Monthly collections",
            "PKR " + format(collected, ",.0f"),
            "Payments recorded this month",
        ),
        (
            "Open complaints",
            complaints.exclude(status__in=["closed", "rejected"]).count(),
            "Service requests in progress",
        ),
        (
            "Visitors inside",
            visitors.filter(status="inside").count(),
            "Live gate activity",
        ),
    ]
    if request.user.role in RESIDENT_ROLES:
        cards[1] = (
            "Active passes",
            visitors.filter(status="approved", expires__gt=timezone.now()).count(),
            "Your upcoming visitors",
        )
    cards = [
        card
        for index, card in enumerate(cards)
        if allowed(
            request.user,
            [
                "invoices",
                "visitors" if request.user.role in RESIDENT_ROLES else "payments",
                "complaints",
                "visitors",
            ][index],
        )
    ]
    if allowed(request.user, "bookings") and len(cards) < 4:
        cards.append(
            (
                "Upcoming bookings",
                scoped(request, "bookings")
                .filter(starts__gt=timezone.now(), status__in=["pending", "approved"])
                .count(),
                "Pending and approved reservations",
            )
        )
    notices = (
        scoped(request, "notices")
        .filter(publish_at__lte=timezone.now())
        .filter(Q(expires__isnull=True) | Q(expires__gt=timezone.now()))[:4]
        if allowed(request.user, "notices")
        else []
    )
    return respond(
        request,
        "dashboard",
        {
            "cards": cards,
            "show_finance": allowed(request.user, "payments"),
            "show_complaints": allowed(request.user, "complaints"),
            "show_visitors": allowed(request.user, "visitors"),
            "show_notices": allowed(request.user, "notices"),
            "trend": trend,
            "complaints": complaints.order_by("-created_at")[:5],
            "visitors": visitors.order_by("-created_at")[:5],
            "notices": notices,
            "property_count": props.count(),
            "occupied": props.exclude(status="vacant").count(),
            "resident_mode": request.user.role in RESIDENT_ROLES,
        },
    )
