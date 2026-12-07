from apps.core.ui import respond
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.complaints.models import Activity
from apps.core.forms import (
    InvoiceForm,
    InvoiceLineSet,
    PaymentForm,
    UserForm,
    model_form,
)
from apps.core.models import Approval
from apps.core.permissions import RESIDENT_ROLES, allowed
from apps.core.registry import REGISTRY
from apps.core.scope import scoped
from apps.core.services import (
    approval_needed,
    audit,
    book_facility,
    booking_decision,
    cancel_invoice,
    cancel_pass,
    submit_approval,
    complaint_transition,
    decide_approval,
    gate_action,
    issue_invoice,
    record_payment,
    require,
    reverse_payment,
    transfer_ownership,
)
from apps.properties.models import Property

from .shared import EXCLUDE_DISPLAY, READONLY_MODULES, check, label, validate_upload


@login_required
def listing(request, module):
    check(request, module)
    qs = scoped(request, module)
    relations = [
        f.name
        for f in REGISTRY[module]._meta.fields
        if f.is_relation and f.name != "society"
    ]
    if relations:
        qs = qs.select_related(*relations)
    query = request.GET.get("q", "").strip()
    search = Q()
    if query:
        for f in REGISTRY[module]._meta.fields:
            if f.get_internal_type() in {
                "CharField",
                "TextField",
                "EmailField",
            } and f.name not in {"password", "token", "identity", "grants", "denials"}:
                search |= Q(**{f.name + "__icontains": query})
        qs = qs.filter(search)
    if module == "invoices":
        qs = qs.select_related("property").prefetch_related("items", "payments")
    if module == "payments":
        qs = qs.select_related("invoice", "recorded_by")
    if module == "visitors":
        qs = qs.select_related("property", "host")
    if module == "complaints":
        qs = qs.select_related("property", "reporter", "assigned_to")
    if module == "audit":
        qs = qs.select_related("actor")
    columns = {
        "properties": ["number", "kind", "size", "status"],
        "residents": ["name", "property", "relationship", "phone", "status"],
        "invoices": [
            "number",
            "property",
            "period",
            "due_date",
            "total",
            "outstanding",
            "status",
        ],
        "payments": ["reference", "invoice", "amount", "method", "reversed"],
        "visitors": ["name", "property", "purpose", "expires", "status"],
        "complaints": [
            "title",
            "category",
            "priority",
            "status",
            "expected_resolution",
        ],
        "facilities": ["name", "capacity", "price", "opens", "closes"],
        "bookings": ["facility", "resident", "starts", "ends", "status"],
        "users": ["email", "role", "is_active"],
        "audit": ["created_at", "actor", "action", "object_id"],
        "approvals": ["operation", "requester", "status"],
        "documents": ["title", "owner", "expires"],
    }.get(
        module,
        [
            f.name
            for f in REGISTRY[module]._meta.fields
            if f.name not in EXCLUDE_DISPLAY
        ][:5],
    )
    page = Paginator(
        qs.order_by("-date_joined" if module == "users" else "-created_at"), 25
    ).get_page(request.GET.get("page"))
    rows = []
    for obj in page:
        rows.append({"obj": obj, "values": [getattr(obj, c, "") for c in columns]})
    can_create = allowed(request.user, module, "create") and module not in {
        "audit",
        "approvals",
        "notifications",
        "ownership",
        "deliveries",
    }
    return respond(
        request,
        "list",
        {
            "module": module,
            "title": label(module),
            "columns": [c.replace("_", " ").title() for c in columns],
            "rows": rows,
            "page": page,
            "query": query,
            "can_create": can_create,
            "can_export": allowed(request.user, module, "export"),
        },
    )


@login_required
def create(request, module):
    check(request, module, "create")
    if module in READONLY_MODULES:
        raise PermissionDenied()
    lines = None
    if module == "invoices":
        lines = InvoiceLineSet(
            request.POST
            if request.method == "POST" and "lines-TOTAL_FORMS" in request.POST
            else None,
            prefix="lines",
        )
        form = InvoiceForm(request.POST or None)
        form.fields["property"].queryset = scoped(request, "properties").filter(
            active=True
        )
    elif module == "payments":
        form = PaymentForm(request.POST or None)
        form.fields["invoice"].queryset = scoped(request, "invoices").exclude(
            status__in=["cancelled", "paid", "draft"]
        )
        if request.method == "GET" and request.GET.get("invoice"):
            try:
                form.initial["invoice"] = form.fields["invoice"].clean(
                    request.GET["invoice"]
                )
            except ValidationError:
                pass
    elif module == "users":
        form = UserForm(request.POST or None, actor=request.user)
    else:
        form = model_form(request, module)
    if (
        request.method == "POST"
        and form.is_valid()
        and (lines is None or lines.is_valid())
    ):
        try:
            with transaction.atomic():
                data = form.cleaned_data
                if module == "invoices":
                    obj = issue_invoice(
                        request.user,
                        data["property"],
                        data["period"],
                        data["due_date"],
                        [(data["description"], data["quantity"], data["unit_price"])]
                        + [
                            (d["description"], d["quantity"], d["unit_price"])
                            for d in (lines.cleaned_data if lines else [])
                            if d
                        ],
                        data["tax"],
                        data["discount"],
                        data["penalty"],
                    )
                elif module == "payments":
                    obj = record_payment(
                        request.user,
                        data["invoice"],
                        data["amount"],
                        data["method"],
                        data["transaction_reference"],
                    )
                elif module == "bookings":
                    obj = book_facility(
                        request.user,
                        data["facility"],
                        data["starts"],
                        data["ends"],
                        data["guests"],
                    )
                else:
                    obj = form.save(commit=False)
                    obj.society = request.society
                    from apps.core.limits import check_capacity

                    if module == "documents":
                        obj.size_bytes = data["file"].size
                    if (
                        module != "users"
                        or obj.is_active
                        and obj.role not in RESIDENT_ROLES
                    ):
                        check_capacity(
                            request.society,
                            module,
                            sum(
                                upload.size
                                for name in ["file", "photo", "attachment", "evidence"]
                                if (upload := request.FILES.get(name))
                            ),
                        )
                    if module == "users":
                        obj.is_superuser = False
                        obj.is_staff = False
                        if data["new_password"]:
                            obj.set_password(data["new_password"])
                    for name in ["host", "reporter", "owner", "reported_by"]:
                        if hasattr(obj, name + "_id"):
                            setattr(obj, name, request.user)
                    if module == "complaints":
                        obj.status = "open"
                        if request.user.role in RESIDENT_ROLES:
                            obj.expected_resolution = timezone.now() + timedelta(
                                hours=request.society.config.get(
                                    "complaint_sla_hours", 48
                                )
                            )
                    if module in {"visitors", "vehicles", "residents", "domestic"}:
                        obj.status = (
                            "pending"
                            if approval_needed(request.user, module)
                            else "approved"
                        )
                    if module == "documents":
                        validate_upload(data["file"])
                    for upload_name in ["attachment", "evidence"]:
                        if data.get(upload_name):
                            validate_upload(data[upload_name])
                    if module == "properties":
                        from apps.societies.models import Society

                        society = Society.objects.select_for_update().get(
                            pk=request.society.pk
                        )
                        if (
                            Property.objects.filter(society=society).count()
                            >= society.property_limit
                        ):
                            raise ValidationError("Property plan limit reached.")
                    if module == "visitors" and (
                        obj.expires <= obj.valid_from or obj.expires <= timezone.now()
                    ):
                        raise ValidationError(
                            "Pass expiry must follow start time and be in the future."
                        )
                    if module == "blackouts":
                        from apps.facilities.models import Facility

                        Facility.objects.select_for_update().get(
                            pk=obj.facility_id, society=request.society
                        )
                    obj.save()
                    if (
                        module in {"visitors", "vehicles", "residents", "domestic"}
                        and obj.status == "pending"
                    ):
                        submit_approval(request.user, module, {"id": str(obj.pk)})
                    if module == "complaints":
                        Activity.objects.create(
                            society=request.society,
                            complaint=obj,
                            author=request.user,
                            message="Complaint submitted",
                        )
                    audit(request.user, module + ".created", obj)
                    if module == "notices":
                        from apps.community.jobs import broadcast_notices

                        broadcast_notices(request.user)
            messages.success(request, "Saved successfully.")
            target = "approvals" if isinstance(obj, Approval) else module
            return (
                redirect("/users/" + str(obj.pk) + "/")
                if module == "users"
                else redirect("/app/" + target + "/" + str(obj.pk) + "/")
            )
        except (ValidationError, ValueError) as exc:
            form.add_error(None, str(exc))
    return respond(
        request,
        "form",
        {
            "form": form,
            "lines": lines,
            "title": "Create " + label(module),
            "subtitle": "Enter the details below to add a record.",
        },
    )


@login_required
def detail(request, module, pk):
    check(request, module)
    obj = get_object_or_404(scoped(request, module), pk=pk)
    excluded = EXCLUDE_DISPLAY | {
        "society",
        "file",
        "is_superuser",
        "is_staff",
        "last_login",
        "identity",
    }
    if module == "users":
        excluded |= {"user_permissions", "groups"}
    fields = [
        (f.verbose_name.title(), getattr(obj, f.name))
        for f in obj._meta.fields
        if f.name not in excluded
    ]
    if module == "invoices":
        fields += [
            ("Total", obj.total),
            ("Paid", obj.paid),
            ("Outstanding", obj.outstanding),
        ]
    if module == "approvals":
        fields += [
            ("Required reviewer", obj.required_role.replace("_", " ").title()),
            (
                "Review progress",
                str(obj.current_stage + 1) + " of " + str(len(obj.stages) or 1),
            ),
        ]
    timeline = []
    if module == "complaints":
        timeline = obj.activities.select_related("author").order_by("created_at")
        if request.user.role in RESIDENT_ROLES:
            timeline = timeline.filter(internal=False)
    return respond(
        request,
        "detail",
        {
            "obj": obj,
            "module": module,
            "title": str(obj),
            "fields": fields,
            "timeline": timeline,
            "can_edit": allowed(request.user, module, "edit")
            and module
            not in {
                "invoices",
                "payments",
                "visitors",
                "complaints",
                "bookings",
                "documents",
            }
            | READONLY_MODULES,
            "can_gate": module == "visitors" and allowed(request.user, module, "gate"),
            "can_reverse": module == "payments"
            and allowed(request.user, module, "reverse"),
            "can_approve": allowed(request.user, module, "approve")
            and (
                module != "approvals"
                or obj.status == "pending"
                and obj.required_role == request.user.role
            ),
            "can_transition": module == "complaints"
            and allowed(request.user, module, "edit"),
            "assignees": REGISTRY["users"]
            .objects.filter(society=request.society, is_active=True)
            .exclude(role__in=["resident", "tenant", "platform_admin"])
            if module == "complaints" and allowed(request.user, module, "edit")
            else [],
            "can_transfer": module == "properties"
            and allowed(request.user, "ownership", "create"),
            "owners": scoped(request, "residents").filter(relationship="owner")
            if module == "properties" and allowed(request.user, "residents")
            else [],
            "can_cancel": module in {"invoices", "visitors", "bookings"}
            and (
                allowed(request.user, module, "cancel")
                or (
                    module in {"visitors", "bookings"}
                    and request.user.role in RESIDENT_ROLES
                )
            ),
        },
    )


@login_required
@transaction.atomic
def edit(request, module, pk):
    check(request, module, "edit")
    if module in {
        "invoices",
        "payments",
        "visitors",
        "complaints",
        "bookings",
        "documents",
        "ownership",
        "audit",
        "approvals",
        "notifications",
        "deliveries",
    }:
        raise PermissionDenied("Use the audited workflow actions instead.")
    obj = get_object_or_404(scoped(request, module), pk=pk)
    before = {
        f.name: str(getattr(obj, f.name))
        for f in obj._meta.fields
        if f.name not in EXCLUDE_DISPLAY | {"new_password"}
    }
    form = (
        UserForm(request.POST or None, instance=obj, actor=request.user)
        if module == "users"
        else model_form(request, module, obj)
    )
    if request.method == "POST" and form.is_valid():
        try:
            changed = form.save(commit=False)
            from apps.core.limits import check_capacity

            if (
                module == "users"
                and changed.is_active
                and changed.role not in RESIDENT_ROLES
                and (
                    before.get("is_active") != "True"
                    or before.get("role") in RESIDENT_ROLES
                )
            ):
                check_capacity(request.society, "users")
            elif request.FILES:
                check_capacity(
                    request.society,
                    module,
                    sum(file.size for file in request.FILES.values()),
                )
            if module == "blackouts":
                from apps.facilities.models import Facility

                Facility.objects.select_for_update().get(
                    pk=changed.facility_id, society=request.society
                )
            if module == "users" and form.cleaned_data["new_password"]:
                changed.set_password(form.cleaned_data["new_password"])
            changed.save()
            audit(
                request.user,
                module + ".edited",
                changed,
                {
                    "old": {k: before.get(k) for k in form.changed_data if k in before},
                    "new": {
                        k: str(getattr(changed, k))
                        for k in form.changed_data
                        if k in before
                    },
                },
            )
            return (
                redirect("/users/" + str(pk) + "/")
                if module == "users"
                else redirect("/app/" + module + "/" + str(pk) + "/")
            )
        except ValidationError as exc:
            form.add_error(None, str(exc))
    return respond(request, "form", {"form": form, "title": "Edit " + label(module)})


@login_required
@require_POST
def action(request, module, pk):
    check(request, module)
    obj = get_object_or_404(scoped(request, module), pk=pk)
    command = request.POST.get("action")
    reason = request.POST.get("reason", "")
    try:
        with transaction.atomic():
            if module == "payments" and command == "reverse":
                reverse_payment(request.user, obj, reason)
            elif module == "visitors" and command in {"entry", "exit", "deny"}:
                gate_action(
                    request.user,
                    obj,
                    command,
                    request.POST.get("gate", "Main gate"),
                    reason,
                )
            elif module == "complaints" and command == "transition":
                assignee = (
                    get_object_or_404(
                        REGISTRY["users"].objects.filter(society=request.society),
                        pk=request.POST["assigned_to"],
                    )
                    if request.POST.get("assigned_to")
                    else None
                )
                complaint_transition(
                    request.user, obj, request.POST["status"], reason, assignee
                )
            elif module == "properties" and command == "transfer":
                transfer_ownership(
                    request.user,
                    obj,
                    get_object_or_404(
                        scoped(request, "residents"), pk=request.POST.get("owner")
                    ),
                )
            elif module == "approvals":
                decide_approval(request.user, obj, command, reason)
            elif module == "bookings" and command in {"approved", "rejected"}:
                booking_decision(request.user, obj, command, reason)
            elif module == "bookings" and command == "cancel":
                booking_decision(request.user, obj, "cancelled", reason)
            elif module == "invoices" and command == "cancel":
                cancel_invoice(request.user, obj, reason)
            elif module == "visitors" and command == "cancel":
                cancel_pass(request.user, obj, reason)
            elif module in {"invoices", "visitors", "bookings"} and command == "cancel":
                if not (
                    request.user.role in RESIDENT_ROLES
                    and module in {"visitors", "bookings"}
                ):
                    require(request.user, module, "cancel")
                obj = REGISTRY[module].objects.select_for_update().get(pk=obj.pk)
                if module == "invoices" and obj.paid:
                    raise ValidationError(
                        "Reverse payments before cancelling an invoice."
                    )
                if module == "visitors" and obj.entered_at:
                    raise ValidationError("Cannot cancel a used pass.")
                if module == "bookings" and obj.starts <= timezone.now():
                    raise ValidationError("Cannot cancel a booking after it starts.")
                obj.status = "cancelled"
                obj.save()
                audit(request.user, module + ".cancelled", obj, {"reason": reason})
            elif module == "notifications" and command == "read":
                obj.read = True
                obj.save()
            else:
                raise ValidationError("Unsupported action.")
        messages.success(request, "Action completed.")
    except ValidationError as exc:
        messages.error(request, str(exc))
    return redirect("/app/" + module + "/" + str(pk) + "/")
