import builtins
from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models

from apps.core.models import TenantModel


class Charge(TenantModel):
    name = models.CharField(max_length=100)
    amount = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0"))]
    )
    recurring = models.BooleanField(default=False)

    def __str__(self):
        return self.name


class Invoice(TenantModel):
    number = models.CharField(max_length=60)
    property = models.ForeignKey("properties.Property", on_delete=models.PROTECT)
    period = models.CharField(max_length=7)
    issue_date = models.DateField()
    due_date = models.DateField()
    tax = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )
    discount = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )
    penalty = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )
    status = models.CharField(max_length=20, default="issued")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["society", "number"], name="unique_invoice_number"
            )
        ]

    @builtins.property
    def subtotal(self):
        return sum((i.amount for i in self.items.all()), Decimal("0"))

    @builtins.property
    def total(self) -> Decimal:
        return self.subtotal + self.tax + self.penalty - self.discount

    @builtins.property
    def paid(self) -> Decimal:
        return sum(
            (p.amount for p in self.payments.filter(reversed=False)), Decimal("0")
        )

    @builtins.property
    def outstanding(self) -> Decimal:
        return self.total - self.paid

    def __str__(self):
        return self.number


class InvoiceItem(TenantModel):
    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="items")
    description = models.CharField(max_length=160)
    quantity = models.PositiveIntegerField(default=1)
    unit_price = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(0)]
    )

    @builtins.property
    def amount(self):
        return self.quantity * self.unit_price

    def __str__(self):
        return self.description


class Payment(TenantModel):
    invoice = models.ForeignKey(
        Invoice, on_delete=models.PROTECT, related_name="payments"
    )
    reference = models.CharField(max_length=60)
    amount = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    method = models.CharField(
        max_length=30,
        choices=[
            (m, m.replace("_", " ").title())
            for m in [
                "cash",
                "bank_transfer",
                "cheque",
                "card",
                "online",
                "wallet",
                "other",
            ]
        ],
    )
    transaction_reference = models.CharField(max_length=120, blank=True)
    recorded_by = models.ForeignKey("accounts.User", on_delete=models.PROTECT)
    reversed = models.BooleanField(default=False)
    reversal_reason = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["society", "reference"], name="unique_receipt"
            )
        ]

    def __str__(self):
        return self.reference
