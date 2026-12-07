from apps.core.ui import respond
import csv
import io
from decimal import Decimal

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse

from django.utils import timezone

from apps.core.registry import REGISTRY
from apps.core.scope import scoped
from apps.core.services import (
    audit,
    require,
)

from .shared import EXCLUDE_DISPLAY, check, label


@login_required
def export(request, module):
    check(request, module, "export")
    if module == "users":
        raise PermissionDenied()
    fields = [
        f.name for f in REGISTRY[module]._meta.fields if f.name not in EXCLUDE_DISPLAY
    ]
    if module == "invoices":
        fields += ["total", "paid", "outstanding"]
    if request.GET.get("format") == "xlsx":
        import xlsxwriter

        out = io.BytesIO()
        workbook = xlsxwriter.Workbook(out, {"in_memory": True})
        sheet = workbook.add_worksheet(label(module)[:31])
        header = workbook.add_format(
            {"bold": True, "bg_color": "#123d42", "font_color": "#ffffff"}
        )
        for column, field in enumerate(fields):
            sheet.write_string(0, column, field.replace("_", " ").title(), header)
            sheet.set_column(column, column, 24)
        for row, obj in enumerate(scoped(request, module).iterator(), 1):
            for column, field in enumerate(fields):
                sheet.write_string(row, column, str(getattr(obj, field, "")))
        sheet.freeze_panes(1, 0)
        sheet.autofilter(0, 0, row if "row" in locals() else 0, len(fields) - 1)
        workbook.close()
        response = HttpResponse(
            out.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = 'attachment; filename="' + module + '.xlsx"'
        audit(request.user, module + ".export_xlsx", request.society)
        return response
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="' + module + '.csv"'
    writer = csv.writer(response)
    writer.writerow(fields)
    for obj in scoped(request, module).iterator():
        row = []
        for f in fields:
            v = str(getattr(obj, f, ""))
            row.append(
                "'" + v if v.startswith(("=", "+", "-", "@", "\t", "\r", "\n")) else v
            )
        writer.writerow(row)
    audit(request.user, module + ".export", request.society)
    return response


@login_required
def reports(request):
    require(request.user, "invoices", "export")
    invoices = list(
        scoped(request, "invoices")
        .exclude(status__in=["cancelled", "draft"])
        .select_related("property")
        .prefetch_related("items", "payments")
    )
    aging = [Decimal("0")] * 4
    defaulters = []
    groups = {"Property": {}, "Resident": {}, "Phase": {}, "Block": {}}
    for inv in invoices:
        if inv.outstanding > 0:
            days = (timezone.localdate() - inv.due_date).days
            idx = 0 if days <= 30 else 1 if days <= 60 else 2 if days <= 90 else 3
            aging[idx] += inv.outstanding
            defaulters.append(inv)
            groups["Property"][str(inv.property)] = (
                groups["Property"].get(str(inv.property), Decimal("0"))
                + inv.outstanding
            )
            for resident in inv.property.occupants.filter(
                status="approved", move_out__isnull=True
            ):
                key = resident.name + " · " + str(inv.property)
                groups["Resident"][key] = (
                    groups["Resident"].get(key, Decimal("0")) + inv.outstanding
                )
            structure = inv.property.structure
            while structure:
                if structure.kind in {"phase", "block"}:
                    kind = structure.kind.title()
                    key = str(structure)
                    groups[kind][key] = (
                        groups[kind].get(key, Decimal("0")) + inv.outstanding
                    )
                structure = structure.parent
    return respond(
        request,
        "reports",
        {
            "aging": zip(
                ["Current / 0–30 days", "31–60 days", "61–90 days", "90+ days"], aging
            ),
            "defaulters": defaulters,
            "total": sum(aging),
            "groups": [
                (kind, sorted(values.items())) for kind, values in groups.items()
            ],
        },
    )
