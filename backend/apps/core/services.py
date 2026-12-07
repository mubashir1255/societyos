from decimal import Decimal, InvalidOperation

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.billing.models import Invoice, InvoiceItem, Payment
from apps.community.models import Notification
from apps.complaints.models import Activity
from apps.facilities.models import Blackout, Booking, Facility
from apps.properties.models import Ownership, Property
from apps.visitors.models import Blacklist, GateEvent, Visitor

from .models import Approval, Audit
from .permissions import allowed
from .request_context import request_ip


def require(user, module, action):
    if not user.society or not user.society.active or not allowed(user, module, action):
        raise PermissionDenied("You do not have permission for this action.")


def audit(user, action, obj, detail=None):
    return Audit.objects.create(
        society=user.society,
        actor=user,
        action=action,
        object_id=str(obj.pk),
        detail=detail or {},
        ip=request_ip.get(),
    )


def notify(user, title, message):
    if user.society:
        notification = Notification.objects.create(
            society=user.society, recipient=user, title=title, message=message
        )
        from django.conf import settings
        from apps.community.models import Delivery

        if getattr(settings, "EMAIL_NOTIFICATIONS", False) and user.email:
            Delivery.objects.get_or_create(
                society=user.society, notification=notification, channel="email"
            )
        return notification


def approval_needed(user, operation):
    return user.role != "society_admin" and bool(
        user.society.config.get("approval_" + operation, False)
    )


def submit_approval(user, operation, payload):
    stages = (
        ["manager", "society_admin"]
        if user.society.config.get("approval_chain") == "manager_admin"
        else ["society_admin"]
    )
    # A manager submitting a request must still receive administrator review.
    if user.role == "manager":
        stages = ["society_admin"]
    approval = Approval.objects.create(
        society=user.society,
        requester=user,
        operation=operation,
        payload=payload,
        stages=stages,
    )
    audit(user, "approval.submitted", approval, {"stages": stages})
    return approval


@transaction.atomic
def record_payment(user, invoice, amount, method, reference=""):
    require(user, "payments", "create")
    from apps.societies.models import Society

    Society.objects.select_for_update().get(pk=user.society_id)
    invoice = Invoice.objects.select_for_update().get(
        pk=invoice.pk, society=user.society
    )
    try:
        amount = Decimal(str(amount))
        if not amount.is_finite() or amount.as_tuple().exponent < -2:
            raise ValueError()
    except (InvalidOperation, ValueError, TypeError):
        raise ValidationError(
            "Amount must be a finite number with at most two decimal places."
        )
    if (
        invoice.status in {"draft", "cancelled"}
        or amount <= 0
        or amount > invoice.outstanding
    ):
        raise ValidationError(
            "Amount must be positive and must not exceed the issued invoice balance."
        )
    if approval_needed(user, "payment"):
        return submit_approval(
            user,
            "payment",
            {
                "invoice": str(invoice.pk),
                "amount": str(amount),
                "method": method,
                "reference": reference,
            },
        )
    if (
        reference
        and Payment.objects.filter(
            society=user.society, transaction_reference=reference
        ).exists()
    ):
        raise ValidationError("This transaction reference was already recorded.")
    payment = Payment.objects.create(
        society=user.society,
        invoice=invoice,
        amount=amount,
        method=method,
        reference="RCPT-" + __import__("secrets").token_hex(8).upper(),
        transaction_reference=reference,
        recorded_by=user,
    )
    invoice.status = "paid" if invoice.outstanding == 0 else "partially_paid"
    invoice.save()
    audit(user, "payment.recorded", payment, {"amount": str(amount)})
    for occupant in invoice.property.occupants.filter(
        user__isnull=False, status="approved"
    ):
        notify(
            occupant.user,
            "Payment received",
            payment.reference + " • PKR " + str(amount),
        )
    return payment


@transaction.atomic
def reverse_payment(user, payment, reason):
    require(user, "payments", "reverse")
    payment = Payment.objects.select_for_update().get(
        pk=payment.pk, society=user.society
    )
    invoice = Invoice.objects.select_for_update().get(pk=payment.invoice_id)
    if payment.reversed or not reason.strip():
        raise ValidationError("Provide a reason; payment must not already be reversed.")
    if approval_needed(user, "reversal"):
        return submit_approval(
            user, "reversal", {"id": str(payment.pk), "reason": reason}
        )
    payment.reversed = True
    payment.reversal_reason = reason
    payment.save()
    invoice.status = "partially_paid" if invoice.paid else "issued"
    invoice.save()
    audit(user, "payment.reversed", payment, {"reason": reason})
    return payment


@transaction.atomic
def issue_invoice(
    user, property, period, due_date, items, tax=0, discount=0, penalty=0
):
    require(user, "invoices", "create")
    if property.society_id != user.society_id:
        raise PermissionDenied()
    inv = Invoice.objects.create(
        society=user.society,
        property=property,
        number="INV-" + __import__("secrets").token_hex(8).upper(),
        period=period,
        issue_date=timezone.localdate(),
        due_date=due_date,
        tax=tax,
        discount=discount,
        penalty=penalty,
    )
    for desc, qty, price in items:
        InvoiceItem.objects.create(
            society=user.society,
            invoice=inv,
            description=desc,
            quantity=qty,
            unit_price=price,
        )
    if not items or inv.total < 0:
        raise ValidationError("Invoice requires line items and a nonnegative total.")
    audit(user, "invoice.issued", inv)
    for occupant in property.occupants.filter(
        user__isnull=False, status="approved", move_out__isnull=True
    ):
        notify(occupant.user, "Invoice issued", inv.number + " · PKR " + str(inv.total))
    return inv


@transaction.atomic
def gate_action(user, visitor, action, gate="Main gate", reason=""):
    require(user, "visitors", "gate")
    visitor = Visitor.objects.select_for_update().get(
        pk=visitor.pk, society=user.society
    )
    now = timezone.now()
    blacklist = Blacklist.objects.filter(society=user.society, active=True).filter(
        Q(expires__isnull=True) | Q(expires__gt=now)
    )
    match = Q(name__iexact=visitor.name)
    if visitor.phone:
        match |= Q(phone=visitor.phone)
    if visitor.vehicle:
        match |= Q(vehicle__iexact=visitor.vehicle)
    if action == "entry":
        if (
            visitor.status != "approved"
            or not visitor.valid_from <= now < visitor.expires
            or visitor.entered_at
            or blacklist.filter(match).exists()
        ):
            raise ValidationError(
                "Entry denied: pass is invalid, expired, already used, unapproved or blacklisted."
            )
        visitor.entered_at = now
        visitor.status = "inside"
    elif action == "exit":
        if visitor.status != "inside" or visitor.exited_at:
            raise ValidationError("Visitor is not currently inside.")
        visitor.exited_at = now
        visitor.status = "exited"
    elif action == "deny":
        if visitor.status not in {"approved", "pending"}:
            raise ValidationError("This pass can no longer be denied.")
        visitor.status = "denied"
    else:
        raise ValidationError("Unknown gate action.")
    visitor.save()
    event = GateEvent.objects.create(
        society=user.society,
        visitor=visitor,
        guard=user,
        action=action,
        gate=gate,
        reason=reason,
    )
    audit(user, "visitor." + action, visitor, {"gate": gate, "reason": reason})
    notify(visitor.host, "Visitor " + action, visitor.name + " at " + gate)
    return event


@transaction.atomic
def book_facility(user, facility, starts, ends, guests=1):
    require(user, "bookings", "create")
    facility = Facility.objects.select_for_update().get(
        pk=facility.pk, society=user.society
    )
    if (
        starts >= ends
        or starts < timezone.now()
        or guests > facility.capacity
        or guests < 1
    ):
        raise ValidationError("Check booking dates and facility capacity.")
    local_start = timezone.localtime(starts)
    local_end = timezone.localtime(ends)
    if (
        local_start.date() != local_end.date()
        or local_start.time() < facility.opens
        or local_end.time() > facility.closes
    ):
        raise ValidationError(
            "Booking must fit within the facility opening hours on one day."
        )
    if Booking.objects.filter(
        facility=facility,
        status__in=["pending", "approved", "blocked"],
        starts__lt=ends,
        ends__gt=starts,
    ).exists():
        raise ValidationError("This time overlaps an existing reservation or blackout.")
    if (ends - starts).total_seconds() > facility.max_duration_minutes * 60:
        raise ValidationError("Booking exceeds the maximum duration.")
    if Blackout.objects.filter(
        facility=facility, starts__lt=ends, ends__gt=starts
    ).exists():
        raise ValidationError("Facility is unavailable during this blackout.")
    booking = Booking.objects.create(
        society=user.society,
        facility=facility,
        resident=user,
        starts=starts,
        ends=ends,
        guests=guests,
        status="pending"
        if facility.approval_required and user.role != "society_admin"
        else "approved",
    )
    audit(user, "booking.created", booking)
    if booking.status == "approved":
        bill_booking(user, booking)
    else:
        submit_approval(user, "booking", {"id": str(booking.pk)})
    return booking


@transaction.atomic
def transfer_ownership(user, property, owner):
    require(user, "ownership", "create")
    property = Property.objects.select_for_update().get(
        pk=property.pk, society=user.society
    )
    if owner.society_id != user.society_id or owner.relationship != "owner":
        raise ValidationError("Choose an owner from this society.")
    if approval_needed(user, "transfer"):
        return submit_approval(
            user, "transfer", {"property": str(property.pk), "owner": str(owner.pk)}
        )
    today = timezone.localdate()
    for previous in Ownership.objects.filter(property=property, end__isnull=True):
        previous.end = today
        previous.save()
    new = Ownership.objects.create(
        society=user.society, property=property, owner=owner, start=today
    )
    audit(user, "property.transferred", property, {"owner": str(owner.pk)})
    return new


@transaction.atomic
def complaint_transition(user, complaint, status, note="", assigned_to=None):
    require(user, "complaints", "edit")
    from apps.complaints.models import Complaint

    complaint = Complaint.objects.select_for_update().get(
        pk=complaint.pk, society=user.society
    )
    transitions = {
        "open": {"assigned", "in_progress", "rejected"},
        "assigned": {"in_progress", "on_hold", "resolved"},
        "in_progress": {"on_hold", "resolved"},
        "on_hold": {"in_progress", "resolved"},
        "resolved": {"closed", "open"},
        "closed": {"open"},
        "rejected": {"open"},
    }
    if status not in transitions.get(complaint.status, set()):
        raise ValidationError("Invalid complaint status transition.")
    if status == "closed" and approval_needed(user, "complaint_close"):
        return submit_approval(
            user, "complaint_close", {"id": str(complaint.pk), "note": note}
        )
    if status in {"closed", "open"} and user.role != "society_admin":
        raise PermissionDenied("Only society admin closes or reopens tickets.")
    if assigned_to and (
        assigned_to.society_id != user.society_id
        or assigned_to.role in {"resident", "tenant", "platform_admin"}
    ):
        raise ValidationError("Invalid assignee.")
    old = complaint.status
    complaint.status = status
    if assigned_to:
        complaint.assigned_to = assigned_to
    if status == "resolved":
        complaint.resolved_at = timezone.now()
    complaint.save()
    Activity.objects.create(
        society=user.society,
        complaint=complaint,
        author=user,
        message=old + " → " + status + (". " + note if note else ""),
    )
    audit(user, "complaint.updated", complaint, {"from": old, "to": status})
    notify(complaint.reporter, "Complaint updated", complaint.title + " • " + status)
    return complaint


@transaction.atomic
def decide_approval(user, approval, decision, note=""):
    require(user, "approvals", "approve")
    approval = Approval.objects.select_for_update().get(
        pk=approval.pk, society=user.society
    )
    if approval.status != "pending" or decision not in {"approved", "rejected"}:
        raise ValidationError("Approval is no longer pending or decision is invalid.")
    if user.role != approval.required_role or user.pk == approval.requester_id:
        raise PermissionDenied(
            "This request requires a different reviewer at the current stage."
        )
    approval.history = [
        *approval.history,
        {
            "actor": str(user.pk),
            "role": user.role,
            "decision": decision,
            "note": note,
            "at": timezone.now().isoformat(),
        },
    ]
    if decision == "approved" and approval.current_stage + 1 < len(approval.stages):
        approval.current_stage += 1
        approval.save()
        audit(user, "approval.stage_approved", approval)
        return approval
    if decision == "approved":
        data = approval.payload
        if approval.operation == "payment":
            inv = Invoice.objects.get(pk=data["invoice"], society=user.society)
            record_payment(
                user, inv, data["amount"], data["method"], data.get("reference", "")
            )
        elif approval.operation in {"visitors", "vehicles", "residents", "domestic"}:
            from .registry import REGISTRY

            obj = REGISTRY[approval.operation].objects.get(
                pk=data["id"], society=user.society
            )
            if obj.status != "pending":
                raise ValidationError("The underlying request is no longer pending.")
            obj.status = "approved"
            obj.save()
        elif approval.operation == "reversal":
            reverse_payment(
                user,
                Payment.objects.get(pk=data["id"], society=user.society),
                data["reason"],
            )
        elif approval.operation == "transfer":
            from apps.residents.models import Resident

            transfer_ownership(
                user,
                Property.objects.get(pk=data["property"], society=user.society),
                Resident.objects.get(pk=data["owner"], society=user.society),
            )
        elif approval.operation == "invoice_cancel":
            cancel_invoice(
                user,
                Invoice.objects.get(pk=data["id"], society=user.society),
                data["reason"],
            )
        elif approval.operation == "complaint_close":
            from apps.complaints.models import Complaint

            complaint_transition(
                user,
                Complaint.objects.get(pk=data["id"], society=user.society),
                "closed",
                data.get("note", ""),
            )
        elif approval.operation == "booking":
            booking_decision(
                user,
                Booking.objects.get(pk=data["id"], society=user.society),
                "approved",
                note,
                _reviewed=True,
            )
        else:
            raise ValidationError("Unsupported approval operation.")
    if decision == "rejected" and approval.operation == "booking":
        booking_decision(
            user,
            Booking.objects.get(pk=approval.payload["id"], society=user.society),
            "rejected",
            note,
            _reviewed=True,
        )
    if decision == "rejected" and approval.operation in {
        "visitors",
        "vehicles",
        "residents",
        "domestic",
    }:
        from .registry import REGISTRY

        obj = REGISTRY[approval.operation].objects.get(
            pk=approval.payload["id"], society=user.society
        )
        if obj.status != "pending":
            raise ValidationError("The underlying request is no longer pending.")
        obj.status = "rejected"
        obj.save()
    approval.status = decision
    approval.reviewer = user
    approval.note = note
    approval.save()
    audit(user, "approval." + decision, approval)
    notify(approval.requester, "Request " + decision, approval.operation)
    return approval


def bill_booking(actor, booking):
    """Charge one flat reservation fee, exactly once, to an approved resident property."""
    if booking.facility.price == 0 or booking.invoice_id:
        return
    from datetime import timedelta
    from apps.residents.models import Resident

    resident = Resident.objects.filter(
        society=booking.society,
        user=booking.resident,
        status="approved",
        move_out__isnull=True,
    ).first()
    if not resident:
        raise ValidationError("A paid booking requires an approved resident property.")
    invoice = Invoice.objects.create(
        society=booking.society,
        property=resident.property,
        number="BOOK-" + __import__("secrets").token_hex(8).upper(),
        period=timezone.localdate().strftime("%Y-%m"),
        issue_date=timezone.localdate(),
        due_date=timezone.localdate() + timedelta(days=7),
    )
    InvoiceItem.objects.create(
        society=booking.society,
        invoice=invoice,
        description=booking.facility.name + " reservation",
        quantity=1,
        unit_price=booking.facility.price,
    )
    booking.invoice = invoice
    booking.save()
    audit(actor, "booking.fee_issued", booking, {"invoice": str(invoice.pk)})
    notify(booking.resident, "Booking invoice issued", invoice.number)


@transaction.atomic
def booking_decision(user, booking, command, reason="", _reviewed=False):
    booking = Booking.objects.select_for_update().get(
        pk=booking.pk, society=user.society
    )
    if command in {"approved", "rejected"}:
        require(user, "bookings", "approve")
        if booking.status != "pending":
            raise ValidationError("Booking is no longer pending.")
        if not _reviewed:
            approval = Approval.objects.filter(
                society=user.society,
                operation="booking",
                status="pending",
                payload__id=str(booking.pk),
            ).first()
            if approval:
                decide_approval(user, approval, command, reason)
                booking.refresh_from_db()
                return booking
    elif command == "cancelled":
        from .permissions import RESIDENT_ROLES

        if user.role in RESIDENT_ROLES:
            if booking.resident_id != user.pk:
                raise PermissionDenied()
            from datetime import timedelta

            if (
                timezone.now() + timedelta(hours=booking.facility.cancellation_hours)
                > booking.starts
            ):
                raise ValidationError("The resident cancellation window has closed.")
        else:
            require(user, "bookings", "cancel")
        if (
            booking.status not in {"pending", "approved"}
            or booking.starts <= timezone.now()
            or not reason.strip()
        ):
            raise ValidationError("Provide a reason for a future active booking.")
        if booking.invoice_id:
            invoice = Invoice.objects.select_for_update().get(pk=booking.invoice_id)
            if invoice.paid:
                raise ValidationError("Reverse the booking payment before cancelling.")
            invoice.status = "cancelled"
            invoice.save()
        Approval.objects.filter(
            society=user.society,
            operation="booking",
            status="pending",
            payload__id=str(booking.pk),
        ).update(status="cancelled")
    else:
        raise ValidationError("Unknown booking decision.")
    booking.status = command
    booking.decision_note = reason
    booking.save()
    if command == "approved":
        bill_booking(user, booking)
    audit(user, "booking." + command, booking, {"reason": reason})
    notify(booking.resident, "Booking " + command, booking.facility.name)
    return booking


@transaction.atomic
def cancel_invoice(user, invoice, reason):
    require(user, "invoices", "cancel")
    invoice = Invoice.objects.select_for_update().get(
        pk=invoice.pk, society=user.society
    )
    if invoice.paid or invoice.status == "cancelled" or not reason.strip():
        raise ValidationError(
            "Provide a reason and reverse payments before cancellation."
        )
    if approval_needed(user, "invoice_cancel"):
        return submit_approval(
            user, "invoice_cancel", {"id": str(invoice.pk), "reason": reason}
        )
    invoice.status = "cancelled"
    invoice.save()
    audit(user, "invoice.cancelled", invoice, {"reason": reason})
    return invoice


@transaction.atomic
def cancel_pass(user, visitor, reason):
    from .permissions import RESIDENT_ROLES

    visitor = Visitor.objects.select_for_update().get(
        pk=visitor.pk, society=user.society
    )
    if user.role in RESIDENT_ROLES:
        if visitor.host_id != user.pk:
            raise PermissionDenied()
    else:
        require(user, "visitors", "cancel")
    if (
        visitor.status not in {"pending", "approved"}
        or visitor.entered_at
        or not reason.strip()
    ):
        raise ValidationError("Provide a reason for an unused active pass.")
    visitor.status = "cancelled"
    visitor.save()
    Approval.objects.filter(
        society=user.society,
        operation="visitors",
        status="pending",
        payload__id=str(visitor.pk),
    ).update(status="cancelled")
    audit(user, "visitor.cancelled", visitor, {"reason": reason})
    return visitor
