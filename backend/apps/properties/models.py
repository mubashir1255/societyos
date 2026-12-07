from django.db import models

from apps.core.models import TenantModel
from apps.core.uploads import private_upload, validate_image


class Structure(TenantModel):
    name = models.CharField(max_length=80)
    kind = models.CharField(
        max_length=20, choices=[(k, k.title()) for k in ["phase", "block", "street"]]
    )
    parent = models.ForeignKey("self", on_delete=models.PROTECT, null=True, blank=True)

    def clean(self):
        super().clean()
        from django.core.exceptions import ValidationError

        if self.parent_id:
            if self.parent_id == self.id:
                raise ValidationError("A structure cannot be its own parent.")
            expected = {"block": "phase", "street": "block"}.get(self.kind)
            if not expected or self.parent.kind != expected:
                raise ValidationError("Use Phase → Block → Street hierarchy.")
        elif self.kind != "phase":
            raise ValidationError("Blocks and streets require a parent.")

    def __str__(self):
        return self.name


class Property(TenantModel):
    photo = models.ImageField(
        upload_to=private_upload, validators=[validate_image], blank=True
    )
    number = models.CharField(max_length=60)
    structure = models.ForeignKey(
        Structure, on_delete=models.PROTECT, null=True, blank=True
    )
    kind = models.CharField(
        max_length=30,
        choices=[
            (k, k.title())
            for k in [
                "plot",
                "house",
                "apartment",
                "flat",
                "shop",
                "office",
                "villa",
                "other",
            ]
        ],
        default="house",
    )
    category = models.CharField(max_length=60, blank=True)
    size = models.CharField(max_length=60, blank=True)
    status = models.CharField(
        max_length=30,
        default="vacant",
        choices=[
            (k, k.replace("_", " ").title())
            for k in [
                "vacant",
                "owner_occupied",
                "tenant_occupied",
                "construction",
                "commercial",
                "suspended",
            ]
        ],
    )
    possession = models.BooleanField(default=False)
    primary_contact = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["society", "number"], name="unique_property_number"
            )
        ]

    def __str__(self):
        return self.number


class Ownership(TenantModel):
    property = models.ForeignKey(
        Property, on_delete=models.PROTECT, related_name="ownerships"
    )
    owner = models.ForeignKey("residents.Resident", on_delete=models.PROTECT)
    start = models.DateField()
    end = models.DateField(null=True, blank=True)

    def __str__(self):
        return str(self.property) + " — " + str(self.owner)
