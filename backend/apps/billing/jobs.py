from datetime import datetime, time, timedelta

from django.db import transaction
from django.utils import timezone

from apps.billing.models import Charge, Invoice
from apps.core.services import audit, issue_invoice, notify
from apps.properties.models import Property
from apps.residents.models import Lease


@transaction.atomic
def generate_monthly(user, period, due_date, structure=None, category=None):
    """Serialize a society's recurring run and skip already billed property/period pairs."""
    from apps.societies.models import Society

    Society.objects.select_for_update().get(pk=user.society_id)
    properties = Property.objects.filter(society=user.society, active=True)
    if structure:
        from apps.properties.models import Structure

        nodes = [structure.pk]
        frontier = nodes
        while frontier:
            frontier = list(
                Structure.objects.filter(
                    society=user.society, parent_id__in=frontier
                ).values_list("pk", flat=True)
            )
            nodes.extend(frontier)
        properties = properties.filter(structure_id__in=nodes)
    if category:
        properties = properties.filter(category=category)
    charges = list(Charge.objects.filter(society=user.society, recurring=True))
    if not charges:
        return []
    created = []
    for prop in properties:
        if (
            Invoice.objects.filter(society=user.society, property=prop, period=period)
            .exclude(booking__isnull=False)
            .exclude(status="cancelled")
            .exists()
        ):
            continue
        created.append(
            issue_invoice(
                user, prop, period, due_date, [(c.name, 1, c.amount) for c in charges]
            )
        )
    audit(
        user,
        "billing.monthly_run",
        user.society,
        {"period": period, "created": len(created)},
    )
    return created


def dispatch_reminders(user):
    today = timezone.localdate()
    count = 0
    day_start = timezone.make_aware(datetime.combine(today, time.min))
    day_end = day_start + timedelta(days=1)
    for invoice in (
        Invoice.objects.filter(society=user.society, due_date__lt=today)
        .exclude(status__in=["paid", "cancelled", "draft"])
        .prefetch_related("items", "payments", "property__occupants__user")
    ):
        if invoice.outstanding <= 0:
            continue
        for occupant in invoice.property.occupants.filter(
            user__isnull=False, status="approved"
        ):
            title = "Overdue invoice " + invoice.number
            if not occupant.user.notification_set.filter(
                title=title, created_at__gte=day_start, created_at__lt=day_end
            ).exists():
                notify(
                    occupant.user, title, "Outstanding PKR " + str(invoice.outstanding)
                )
                count += 1
    for lease in Lease.objects.filter(
        society=user.society,
        end__gte=today,
        end__lte=today + __import__("datetime").timedelta(days=30),
    ).select_related("resident__user"):
        if lease.resident.user:
            title = "Lease expires " + str(lease.end)
            if not lease.resident.user.notification_set.filter(
                title=title, created_at__gte=day_start, created_at__lt=day_end
            ).exists():
                notify(
                    lease.resident.user, title, "Please contact your landlord to renew."
                )
                count += 1
    audit(user, "reminders.dispatched", user.society, {"count": count})
    return count
