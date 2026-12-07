from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    email = models.EmailField(unique=True)
    society = models.ForeignKey(
        "societies.Society", on_delete=models.PROTECT, null=True, blank=True
    )
    role = models.CharField(
        max_length=30,
        default="resident",
        choices=[
            (r, r.replace("_", " ").title())
            for r in [
                "platform_admin",
                "society_admin",
                "manager",
                "accounts_manager",
                "security_manager",
                "guard",
                "complaint_manager",
                "facility_manager",
                "staff",
                "resident",
                "tenant",
            ]
        ],
    )
    grants = models.JSONField(default=list, blank=True)
    denials = models.JSONField(default=list, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    email_verified = models.BooleanField(default=False)
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["username"]


class LoginAttempt(models.Model):
    key = models.CharField(max_length=64, unique=True)
    failures = models.PositiveIntegerField(default=0)
    expires = models.DateTimeField()
