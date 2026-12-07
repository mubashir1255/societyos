from apps.core.ui import respond
import io

from django.contrib.auth.decorators import login_required
from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404

from apps.core.scope import scoped
from apps.core.services import (
    audit,
)

from .shared import EXCLUDE_DISPLAY, check, label


@login_required
def media(request, module, pk, field):
    check(request, module)
    obj = get_object_or_404(scoped(request, module), pk=pk)
    if field not in {"photo", "attachment", "evidence"} or not getattr(
        obj, field, None
    ):
        raise Http404()
    file = getattr(obj, field)
    response = FileResponse(
        file.open("rb"),
        as_attachment=field != "photo",
        filename=file.name.split("/")[-1],
    )
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    audit(request.user, "media.downloaded", obj, {"field": field})
    return response


@login_required
def logo(request):
    if not request.society or not request.society.logo:
        raise Http404()
    response = FileResponse(request.society.logo.open("rb"))
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response


@login_required
def download(request, pk):
    check(request, "documents")
    doc = get_object_or_404(scoped(request, "documents"), pk=pk)
    response = FileResponse(
        doc.file.open("rb"), as_attachment=True, filename=doc.file.name.split("/")[-1]
    )
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    audit(request.user, "document.downloaded", doc)
    return response


@login_required
def print_record(request, module, pk):
    check(request, module)
    obj = get_object_or_404(scoped(request, module), pk=pk)
    if module not in {"invoices", "payments", "visitors", "complaints", "vehicles"}:
        raise Http404()
    return respond(
        request,
        "print",
        {"obj": obj, "module": module, "society": request.society},
    )


@login_required
def pdf_record(request, module, pk):
    check(request, module)
    obj = get_object_or_404(scoped(request, module), pk=pk)
    if module not in {"invoices", "payments", "visitors", "complaints", "vehicles"}:
        raise Http404()
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    out = io.BytesIO()
    c = canvas.Canvas(out, pagesize=A4)
    if request.society.logo:
        from reportlab.lib.utils import ImageReader

        with request.society.logo.open("rb") as logo_file:
            c.drawImage(
                ImageReader(logo_file),
                480,
                758,
                width=60,
                height=60,
                preserveAspectRatio=True,
                mask="auto",
            )
    c.setFont("Helvetica-Bold", 22)
    c.drawString(45, 790, "DPO HABITAT")
    c.setFont("Helvetica", 12)
    c.drawString(45, 767, request.society.name)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(45, 725, label(module) + " | " + str(obj))
    y = 685
    for f in obj._meta.fields:
        if f.name in EXCLUDE_DISPLAY | {
            "society",
            "identity",
            "host",
            "reporter",
            "recorded_by",
        }:
            continue
        value = str(getattr(obj, f.name, ""))
        c.setFont("Helvetica", 10)
        for line in __import__("textwrap").wrap(
            f.name.replace("_", " ").title() + ": " + value, 95
        ):
            c.drawString(45, y, line)
            y -= 17
            if y < 60:
                c.showPage()
                y = 790
    if module == "invoices":
        for item in obj.items.all():
            c.drawString(45, y, item.description + "   PKR " + str(item.amount))
            y -= 20
        c.drawString(
            45,
            y,
            "Total: PKR "
            + str(obj.total)
            + " | Outstanding: PKR "
            + str(obj.outstanding),
        )
    if module == "visitors":
        import qrcode
        from reportlab.lib.utils import ImageReader

        image = qrcode.make(
            settings.PUBLIC_ORIGIN.rstrip("/") + "/gate/?token=" + obj.token
        )
        qr_bytes = io.BytesIO()
        image.save(qr_bytes, format="PNG")
        qr_bytes.seek(0)
        if y < 250:
            c.showPage()
            y = 790
        c.drawImage(ImageReader(qr_bytes), 45, y - 210, width=180, height=180)
    c.save()
    response = HttpResponse(out.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = (
        'attachment; filename="' + module + "-" + str(obj.pk) + '.pdf"'
    )
    return response
