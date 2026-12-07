from apps.accounts.models import User
from apps.billing.models import Charge, Invoice, Payment
from apps.community.models import (
    Document,
    Employee,
    Notice,
    Notification,
    Vehicle,
    Delivery,
)
from apps.complaints.models import Complaint
from apps.core.models import Approval, Audit
from apps.facilities.models import Blackout, Booking, Facility
from apps.properties.models import Ownership, Property, Structure
from apps.residents.models import DomesticWorker, Household, Lease, Resident
from apps.visitors.models import Blacklist, Incident, Visitor

REGISTRY = dict(
    zip(
        [
            "properties",
            "structure",
            "ownership",
            "residents",
            "leases",
            "households",
            "domestic",
            "charges",
            "invoices",
            "payments",
            "visitors",
            "blacklist",
            "incidents",
            "complaints",
            "facilities",
            "bookings",
            "vehicles",
            "staff",
            "notices",
            "notifications",
            "documents",
            "approvals",
            "audit",
            "users",
        ],
        [
            Property,
            Structure,
            Ownership,
            Resident,
            Lease,
            Household,
            DomesticWorker,
            Charge,
            Invoice,
            Payment,
            Visitor,
            Blacklist,
            Incident,
            Complaint,
            Facility,
            Booking,
            Vehicle,
            Employee,
            Notice,
            Notification,
            Document,
            Approval,
            Audit,
            User,
        ],
    )
)
LABELS = {
    "blackouts": "Facility blackouts",
    "domestic": "Domestic workers",
    "structure": "Society structure",
    "ownership": "Ownership history",
    "leases": "Tenancies",
    "charges": "Charge catalogue",
    "staff": "Staff directory",
    "audit": "Audit trail",
    "approvals": "Approval centre",
    "users": "Users & roles",
}
ICONS = dict(
    zip(
        REGISTRY,
        [
            "⌂",
            "▦",
            "◇",
            "◎",
            "▤",
            "♧",
            "♙",
            "◉",
            "▣",
            "↗",
            "◈",
            "⊘",
            "⚑",
            "☷",
            "◷",
            "▦",
            "▰",
            "♙",
            "▧",
            "♧",
            "▤",
            "✓",
            "≡",
            "◎",
        ],
    )
)
REGISTRY["blackouts"] = Blackout
ICONS["blackouts"] = "⊘"

REGISTRY["deliveries"] = Delivery
ICONS["deliveries"] = "↗"
LABELS["deliveries"] = "Notification delivery log"
