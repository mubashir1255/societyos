from django.db import models

from apps.core.models import TenantModel
from apps.core.uploads import private_upload, validate_image, validate_document


class Vehicle(TenantModel):
    photo = models.ImageField(
        upload_to=private_upload, validators=[validate_image], blank=True
    )
    property = models.ForeignKey("properties.Property", on_delete=models.PROTECT)
    registration = models.CharField(max_length=40)
    make = models.CharField(max_length=80)
    model = models.CharField(max_length=80)
    color = models.CharField(max_length=40)
    status = models.CharField(max_length=20, default="pending")
    expires = models.DateField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["society", "registration"], name="unique_vehicle"
            )
        ]

    def __str__(self):
        return self.registration


class Employee(TenantModel):
    photo = models.ImageField(
        upload_to=private_upload, validators=[validate_image], blank=True
    )
    name = models.CharField(max_length=120)
    employee_id = models.CharField(max_length=40)
    department = models.CharField(max_length=50)
    designation = models.CharField(max_length=100)
    phone = models.CharField(max_length=30)
    joining_date = models.DateField()
    shift = models.CharField(max_length=80)
    status = models.CharField(max_length=20, default="active")

    def __str__(self):
        return self.name


class Notice(TenantModel):
    attachment = models.FileField(
        upload_to=private_upload, validators=[validate_document], blank=True
    )
    title = models.CharField(max_length=160)
    body = models.TextField()
    priority = models.CharField(max_length=20, default="normal")
    target_role = models.CharField(max_length=30, blank=True)
    publish_at = models.DateTimeField()
    expires = models.DateTimeField(null=True, blank=True)
    target_structure = models.ForeignKey(
        "properties.Structure", on_delete=models.PROTECT, null=True, blank=True
    )
    target_user = models.ForeignKey(
        "accounts.User", on_delete=models.PROTECT, null=True, blank=True
    )
    broadcast_at = models.DateTimeField(null=True, blank=True, editable=False)

    def clean(self):
        super().clean()
        from django.core.exceptions import ValidationError

        from apps.accounts.models import User

        if self.target_role and self.target_role not in {
            c[0] for c in User._meta.get_field("role").choices
        }:
            raise ValidationError("Choose a valid target role.")
        if self.expires and self.publish_at and self.expires <= self.publish_at:
            raise ValidationError("Notice expiry must follow publication.")

    def __str__(self):
        return self.title


class Notification(TenantModel):
    recipient = models.ForeignKey("accounts.User", on_delete=models.PROTECT)
    title = models.CharField(max_length=160)
    message = models.TextField()
    read = models.BooleanField(default=False)

    def __str__(self):
        return self.title


class Document(TenantModel):
    title = models.CharField(max_length=160)
    owner = models.ForeignKey("accounts.User", on_delete=models.PROTECT)
    property = models.ForeignKey(
        "properties.Property", on_delete=models.PROTECT, null=True, blank=True
    )
    file = models.FileField(upload_to=private_upload, validators=[validate_document])
    expires = models.DateField(null=True, blank=True)
    size_bytes = models.PositiveBigIntegerField(default=0, editable=False)

    def __str__(self):
        return self.title


class Delivery(TenantModel):
    notification = models.ForeignKey("community.Notification", on_delete=models.PROTECT)
    channel = models.CharField(max_length=20, default="email")
    status = models.CharField(max_length=20, default="pending")
    attempts = models.PositiveIntegerField(default=0)
    next_attempt = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    error = models.CharField(max_length=240, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["notification", "channel"], name="unique_notification_channel"
            )
        ]

    def __str__(self):
        return str(self.notification)
