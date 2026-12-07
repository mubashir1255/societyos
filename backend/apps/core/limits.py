"""Serialized checks for tenant subscription capacity."""

from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.societies.models import Society


def check_capacity(society, module, upload_size=0):
    # Call inside the same atomic transaction as the insert. This row lock
    # prevents concurrent requests from both consuming the final available slot.
    society = Society.objects.select_for_update().get(pk=society.pk)
    if module == "users":
        from apps.accounts.models import User

        count = (
            User.objects.filter(society=society, is_active=True)
            .exclude(role__in=["resident", "tenant", "platform_admin"])
            .count()
        )
        if count >= society.staff_limit:
            raise ValidationError("Staff account plan limit reached.")
    elif module == "visitors":
        from datetime import datetime, time
        from apps.visitors.models import Visitor

        day = timezone.localdate().replace(day=1)
        start = timezone.make_aware(datetime.combine(day, time.min))
        if (
            Visitor.objects.filter(society=society, created_at__gte=start).count()
            >= society.monthly_visitor_limit
        ):
            raise ValidationError("Monthly visitor plan limit reached.")
    if upload_size or module == "documents":
        from pathlib import Path
        from django.conf import settings
        from apps.community.models import Document

        directory = Path(settings.MEDIA_ROOT) / "tenants" / str(society.pk)
        size = (
            sum(path.stat().st_size for path in directory.rglob("*") if path.is_file())
            if directory.exists()
            else 0
        )
        for document in Document.objects.filter(society=society).exclude(
            file__startswith="tenants/"
        ):
            try:
                size += document.file.size
            except OSError:
                pass
        if size + upload_size > society.storage_limit_mb * 1024 * 1024:
            raise ValidationError("Document storage plan limit reached.")
