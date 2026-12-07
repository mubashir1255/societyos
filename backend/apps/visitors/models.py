import secrets

from django.db import models

from apps.core.models import TenantModel
from apps.core.uploads import private_upload, validate_image


def token():
    return secrets.token_urlsafe(32)


class Visitor(TenantModel):
    photo = models.ImageField(
        upload_to=private_upload, validators=[validate_image], blank=True
    )
    name = models.CharField(max_length=120)
    phone = models.CharField(max_length=30)
    vehicle = models.CharField(max_length=40, blank=True)
    kind = models.CharField(max_length=30, default="guest")
    purpose = models.CharField(max_length=200)
    property = models.ForeignKey("properties.Property", on_delete=models.PROTECT)
    host = models.ForeignKey("accounts.User", on_delete=models.PROTECT)
    valid_from = models.DateTimeField()
    expires = models.DateTimeField()
    token = models.CharField(max_length=64, default=token, unique=True, editable=False)
    status = models.CharField(max_length=20, default="approved")
    entered_at = models.DateTimeField(null=True, blank=True)
    exited_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.name


class GateEvent(TenantModel):
    visitor = models.ForeignKey(Visitor, on_delete=models.PROTECT)
    guard = models.ForeignKey("accounts.User", on_delete=models.PROTECT)
    action = models.CharField(max_length=20)
    gate = models.CharField(max_length=80)
    reason = models.TextField(blank=True)

    def __str__(self):
        return self.action


class Blacklist(TenantModel):
    name = models.CharField(max_length=120)
    phone = models.CharField(max_length=30, blank=True)
    vehicle = models.CharField(max_length=40, blank=True)
    reason = models.TextField()
    expires = models.DateTimeField(null=True, blank=True)
    active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class Incident(TenantModel):
    title = models.CharField(max_length=160)
    description = models.TextField()
    severity = models.CharField(max_length=20, default="medium")
    reported_by = models.ForeignKey("accounts.User", on_delete=models.PROTECT)

    def __str__(self):
        return self.title
