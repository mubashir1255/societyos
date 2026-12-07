import uuid

from django.db import models
from apps.core.uploads import private_upload, validate_image


class Society(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=160)
    active = models.BooleanField(default=True)
    plan = models.CharField(max_length=30, default="Professional")
    property_limit = models.PositiveIntegerField(default=1000)
    staff_limit = models.PositiveIntegerField(default=100)
    storage_limit_mb = models.PositiveIntegerField(default=1024)
    monthly_visitor_limit = models.PositiveIntegerField(default=10000)
    brand_color = models.CharField(max_length=7, default="#087f73")
    contact = models.CharField(max_length=240, blank=True)
    config = models.JSONField(default=dict, blank=True)
    logo = models.ImageField(
        upload_to=private_upload, validators=[validate_image], blank=True
    )

    def __str__(self):
        return self.name
