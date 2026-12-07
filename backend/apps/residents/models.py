from django.db import models

from apps.core.models import TenantModel
from apps.core.uploads import private_upload, validate_image


class Resident(TenantModel):
    photo = models.ImageField(
        upload_to=private_upload, validators=[validate_image], blank=True
    )
    user = models.OneToOneField(
        "accounts.User", on_delete=models.PROTECT, null=True, blank=True
    )
    property = models.ForeignKey(
        "properties.Property", on_delete=models.PROTECT, related_name="occupants"
    )
    name = models.CharField(max_length=120)
    relationship = models.CharField(
        max_length=20,
        choices=[(r, r.title()) for r in ["owner", "tenant", "family"]],
        default="owner",
    )
    phone = models.CharField(max_length=30)
    alternate_phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    identity = models.CharField(max_length=100, blank=True)
    emergency_contact = models.CharField(max_length=150, blank=True)
    address = models.TextField(blank=True)
    move_in = models.DateField()
    move_out = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        default="approved",
        choices=[
            (s, s.title()) for s in ["pending", "approved", "inactive", "rejected"]
        ],
    )

    def __str__(self):
        return self.name


class Lease(TenantModel):
    resident = models.ForeignKey(Resident, on_delete=models.PROTECT)
    landlord = models.ForeignKey(Resident, on_delete=models.PROTECT, related_name="+")
    property = models.ForeignKey("properties.Property", on_delete=models.PROTECT)
    start = models.DateField()
    end = models.DateField()
    rent = models.DecimalField(max_digits=12, decimal_places=2)

    def clean(self):
        super().clean()
        from django.core.exceptions import ValidationError

        if self.start and self.end and self.end <= self.start:
            raise ValidationError("Lease end must follow its start.")
        if self.rent is not None and self.rent < 0:
            raise ValidationError("Rent cannot be negative.")

    def __str__(self):
        return str(self.resident)


class Household(TenantModel):
    resident = models.ForeignKey(Resident, on_delete=models.PROTECT)
    name = models.CharField(max_length=120)
    relation = models.CharField(max_length=50)
    phone = models.CharField(max_length=30, blank=True)
    access = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class DomesticWorker(TenantModel):
    photo = models.ImageField(
        upload_to=private_upload, validators=[validate_image], blank=True
    )
    property = models.ForeignKey("properties.Property", on_delete=models.PROTECT)
    name = models.CharField(max_length=120)
    kind = models.CharField(max_length=50)
    identity = models.CharField(max_length=100)
    phone = models.CharField(max_length=30)
    working_days = models.CharField(max_length=100)
    access_hours = models.CharField(max_length=80)
    expires = models.DateField()
    status = models.CharField(max_length=20, default="pending")

    def __str__(self):
        return self.name
