from apps.core.ui import respond
import csv
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, Http404

from django.db.models import Count
from django.utils import timezone
from apps.core.scope import scoped
from apps.core.services import require, audit


@login_required
def facility_availability(request, pk):
    from django.shortcuts import get_object_or_404
    from apps.facilities.models import Booking, Blackout

    require(request.user, "facilities", "view")
    facility = get_object_or_404(scoped(request, "facilities"), pk=pk)
    bookings = Booking.objects.filter(
        facility=facility,
        society=request.society,
        ends__gt=timezone.now(),
        status__in=["pending", "approved", "blocked"],
    ).order_by("starts")[:100]
    blackouts = Blackout.objects.filter(
        facility=facility, society=request.society, ends__gt=timezone.now()
    ).order_by("starts")[:100]
    slots = sorted(
        [(b.starts, b.ends, "Reserved") for b in bookings]
        + [(b.starts, b.ends, "Unavailable") for b in blackouts]
    )
    return respond(request, "availability", {"facility": facility, "slots": slots})


@login_required
def operations(request):
    kind = request.GET.get("kind", "complaints")
    module = {
        "complaints": "complaints",
        "security": "visitors",
        "facilities": "bookings",
        "staff": "staff",
    }.get(kind)
    if not module:
        raise Http404()
    require(request.user, module, "export")
    qs = scoped(request, module)
    rows = []
    if kind == "complaints":
        rows = [
            ("Status: " + x["status"], x["total"])
            for x in qs.values("status").annotate(total=Count("pk"))
        ]
        rows += [
            ("Category: " + x["category"], x["total"])
            for x in qs.values("category").annotate(total=Count("pk"))
        ]
        rows.append(
            (
                "SLA overdue",
                qs.filter(expected_resolution__lt=timezone.now())
                .exclude(status__in=["closed", "resolved", "rejected"])
                .count(),
            )
        )
        rows += [
            ("Assigned: " + (x["assigned_to__email"] or "Unassigned"), x["total"])
            for x in qs.values("assigned_to__email").annotate(total=Count("pk"))
        ]
    elif kind == "security":
        rows = [
            ("Status: " + x["status"], x["total"])
            for x in qs.values("status").annotate(total=Count("pk"))
        ]
        rows += [
            ("Type: " + x["kind"], x["total"])
            for x in qs.values("kind").annotate(total=Count("pk"))
        ]
        rows.append(
            (
                "Overstaying inside",
                qs.filter(status="inside", expires__lt=timezone.now()).count(),
            )
        )
    elif kind == "facilities":
        rows = [
            ("Status: " + x["status"], x["total"])
            for x in qs.values("status").annotate(total=Count("pk"))
        ]
        usage = {}
        for b in qs.filter(status="approved").select_related("facility"):
            usage[b.facility.name] = (
                usage.get(b.facility.name, 0)
                + (b.ends - b.starts).total_seconds() / 3600
            )
        rows += [("Reserved hours: " + k, round(v, 2)) for k, v in usage.items()]
    else:
        rows = [
            ("Department: " + x["department"], x["total"])
            for x in qs.values("department").annotate(total=Count("pk"))
        ]
        rows += [
            ("Status: " + x["status"], x["total"])
            for x in qs.values("status").annotate(total=Count("pk"))
        ]
    if request.GET.get("format") == "csv":
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="{kind}-summary.csv"'
        writer = csv.writer(response)
        writer.writerow(["Metric", "Value"])
        for title, value in rows:
            writer.writerow(
                [
                    "'" + title if title.startswith(("=", "+", "-", "@")) else title,
                    value,
                ]
            )
        audit(request.user, "report." + kind, request.society)
        return response
    return respond(
        request,
        "operations",
        {"title": kind.title() + " report", "kind": kind, "rows": rows},
    )
