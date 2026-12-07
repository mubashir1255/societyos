from django.db import models
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator

from apps.core.models import TenantModel


class Facility(TenantModel):
    name = models.CharField(max_length=120)
    capacity = models.PositiveIntegerField(default=10)
    price = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    opens = models.TimeField()
    closes = models.TimeField()
    rules = models.TextField(blank=True)
    approval_required = models.BooleanField(default=True)
    max_duration_minutes = models.PositiveIntegerField(
        default=480, validators=[MinValueValidator(1)]
    )
    cancellation_hours = models.PositiveIntegerField(default=0)

    def clean(self):
        super().clean()
        if self.opens and self.closes and self.opens >= self.closes:
            raise ValidationError("Closing time must follow opening time.")
        if self.price is not None and self.price < 0:
            raise ValidationError("Price cannot be negative.")
        if self.capacity < 1:
            raise ValidationError("Capacity must be at least one.")

    def __str__(self):
        return self.name


class Booking(TenantModel):
    facility = models.ForeignKey(Facility, on_delete=models.PROTECT)
    resident = models.ForeignKey("accounts.User", on_delete=models.PROTECT)
    starts = models.DateTimeField()
    ends = models.DateTimeField()
    guests = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=20, default="pending")
    invoice = models.OneToOneField(
        "billing.Invoice", on_delete=models.PROTECT, null=True, blank=True
    )
    decision_note = models.TextField(blank=True)

    def __str__(self):
        return str(self.facility)


class Blackout(TenantModel):
    facility = models.ForeignKey(Facility, on_delete=models.PROTECT)
    starts = models.DateTimeField()
    ends = models.DateTimeField()
    reason = models.CharField(max_length=160)

    def clean(self):
        super().clean()
        if self.starts and self.ends and self.ends <= self.starts:
            raise ValidationError("Blackout end must follow its start.")
        if (
            self.facility_id
            and self.starts
            and self.ends
            and Booking.objects.filter(
                facility_id=self.facility_id,
                status__in=["pending", "approved", "blocked"],
                starts__lt=self.ends,
                ends__gt=self.starts,
            ).exists()
        ):
            raise ValidationError(
                "Cancel overlapping reservations before blocking this time."
            )

    def __str__(self):
        return self.reason
