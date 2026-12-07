import uuid

from django.core.exceptions import ValidationError
from django.db import models


class TenantQuerySet(models.QuerySet):
    def for_society(self, society):
        return self.filter(society=society) if society else self.none()


class TenantModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    society = models.ForeignKey("societies.Society", on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    objects = TenantQuerySet.as_manager()

    class Meta:
        abstract = True

    def clean(self):
        if not self.society_id:
            return
        for field in self._meta.fields:
            if (
                field.is_relation
                and field.name != "society"
                and getattr(self, field.attname, None)
            ):
                obj = getattr(self, field.name)
                if hasattr(obj, "society_id") and obj.society_id != self.society_id:
                    raise ValidationError(
                        {field.name: "Record belongs to a different society."}
                    )

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)


class Audit(TenantModel):
    actor = models.ForeignKey(
        "accounts.User", on_delete=models.PROTECT, null=True, blank=True
    )
    action = models.CharField(max_length=100)
    object_id = models.CharField(max_length=100, blank=True)
    detail = models.JSONField(default=dict, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    def __str__(self):
        return self.action


class Approval(TenantModel):
    requester = models.ForeignKey(
        "accounts.User", on_delete=models.PROTECT, related_name="+"
    )
    operation = models.CharField(max_length=60)
    payload = models.JSONField(default=dict)
    status = models.CharField(max_length=20, default="pending")
    reviewer = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    note = models.TextField(blank=True)
    stages = models.JSONField(default=list, blank=True)
    current_stage = models.PositiveIntegerField(default=0)
    history = models.JSONField(default=list, blank=True)

    def __str__(self):
        return self.operation

    @property
    def required_role(self):
        stages = self.stages or ["society_admin"]
        return stages[min(self.current_stage, len(stages) - 1)]
