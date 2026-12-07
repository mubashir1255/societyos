from django.db import models

from apps.core.models import TenantModel
from apps.core.uploads import private_upload, validate_document


class Complaint(TenantModel):
    evidence = models.FileField(
        upload_to=private_upload, validators=[validate_document], blank=True
    )
    property = models.ForeignKey("properties.Property", on_delete=models.PROTECT)
    reporter = models.ForeignKey(
        "accounts.User", on_delete=models.PROTECT, related_name="+"
    )
    title = models.CharField(max_length=160)
    description = models.TextField()
    category = models.CharField(
        max_length=40,
        choices=[
            (s, s.title())
            for s in [
                "water",
                "electricity",
                "sewerage",
                "security",
                "garbage",
                "roads",
                "maintenance",
                "noise",
                "other",
            ]
        ],
    )
    priority = models.CharField(
        max_length=20,
        choices=[(s, s.title()) for s in ["low", "medium", "high", "emergency"]],
        default="medium",
    )
    status = models.CharField(max_length=20, default="open")
    assigned_to = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    expected_resolution = models.DateTimeField()
    resolved_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.title


class Activity(TenantModel):
    complaint = models.ForeignKey(
        Complaint, on_delete=models.PROTECT, related_name="activities"
    )
    author = models.ForeignKey("accounts.User", on_delete=models.PROTECT)
    message = models.TextField()
    internal = models.BooleanField(default=False)

    def __str__(self):
        return self.message[:80]
