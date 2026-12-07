from datetime import timedelta
from types import SimpleNamespace
from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from apps.accounts.models import User
from apps.community.models import Delivery, Document, Notice
from apps.complaints.models import Complaint
from apps.core.scope import scoped
from apps.core.services import notify, audit


@transaction.atomic
def broadcast_notices(admin):
    count = 0
    for notice in (
        Notice.objects.select_for_update()
        .filter(
            society=admin.society,
            publish_at__lte=timezone.now(),
            broadcast_at__isnull=True,
        )
        .filter(Q(expires__isnull=True) | Q(expires__gt=timezone.now()))
    ):
        for user in User.objects.filter(society=admin.society, is_active=True).exclude(
            role="platform_admin"
        ):
            context = SimpleNamespace(user=user, society=admin.society)
            if (
                user.role == "society_admin"
                or scoped(context, "notices").filter(pk=notice.pk).exists()
            ):
                notify(
                    user,
                    ("Emergency: " if notice.priority == "emergency" else "Notice: ")
                    + notice.title,
                    notice.body[:2000],
                )
                count += 1
        notice.broadcast_at = timezone.now()
        notice.save()
        audit(admin, "notice.broadcast", notice)
    return count


def additional_reminders(admin):
    now = timezone.now()
    start = timezone.localtime(now).replace(hour=0, minute=0, second=0, microsecond=0)

    def once(user, title, body):
        if not user.notification_set.filter(
            title=title, created_at__gte=start
        ).exists():
            notify(user, title, body)

    for document in Document.objects.filter(
        society=admin.society,
        expires__gte=timezone.localdate(),
        expires__lte=timezone.localdate() + timedelta(days=30),
    ).select_related("owner"):
        once(
            document.owner,
            "Document expiring: " + document.title,
            str(document.expires),
        )
    admins = User.objects.filter(
        society=admin.society, role="society_admin", is_active=True
    )
    for complaint in Complaint.objects.filter(
        society=admin.society, expected_resolution__lt=now
    ).exclude(status__in=["closed", "resolved", "rejected"]):
        for reviewer in admins:
            once(
                reviewer,
                "SLA overdue: " + complaint.title,
                "Ticket " + str(complaint.pk),
            )


def dispatch_deliveries(limit=100):
    """At-least-once SMTP delivery; a crash after SMTP acceptance can duplicate mail."""
    sent = 0
    ids = list(
        Delivery.objects.filter(status="pending", society__active=True)
        .filter(Q(next_attempt__isnull=True) | Q(next_attempt__lte=timezone.now()))
        .order_by("created_at")
        .values_list("pk", flat=True)[:limit]
    )
    for pk in ids:
        with transaction.atomic():
            delivery = (
                Delivery.objects.select_for_update()
                .select_related("notification__recipient")
                .get(pk=pk)
            )
            if delivery.status != "pending":
                continue
            delivery.attempts += 1
            try:
                if delivery.channel != "email" or not settings.EMAIL_NOTIFICATIONS:
                    raise RuntimeError("Delivery channel is not enabled")
                notification = delivery.notification
                accepted = send_mail(
                    notification.title,
                    notification.message,
                    settings.DEFAULT_FROM_EMAIL,
                    [notification.recipient.email],
                    fail_silently=False,
                )
                if accepted != 1:
                    raise RuntimeError("SMTP did not accept the message")
                delivery.status = "sent"
                delivery.sent_at = timezone.now()
                delivery.error = ""
                sent += 1
            except Exception as exc:
                delivery.error = type(exc).__name__
                delivery.status = "failed" if delivery.attempts >= 5 else "pending"
                delivery.next_attempt = timezone.now() + timedelta(
                    minutes=2**delivery.attempts
                )
            delivery.save()
    return sent
