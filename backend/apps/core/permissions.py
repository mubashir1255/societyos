RESIDENT_ROLES = {"resident", "tenant"}
READ = {"resident", "tenant", "guard"}
MODULES = [
    "blackouts",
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
]
ROLE_MODULES = {
    "manager": set(MODULES) - {"users", "audit", "payments", "charges"},
    "accounts_manager": {"charges", "invoices", "payments", "properties", "residents"},
    "security_manager": {
        "visitors",
        "blacklist",
        "incidents",
        "vehicles",
        "properties",
        "residents",
    },
    "guard": {"visitors", "incidents", "vehicles", "properties"},
    "complaint_manager": {"complaints", "properties", "residents", "staff"},
    "facility_manager": {"facilities", "bookings", "blackouts"},
    "staff": {"complaints", "notices", "notifications"},
    "resident": {
        "invoices",
        "payments",
        "visitors",
        "complaints",
        "facilities",
        "bookings",
        "vehicles",
        "notices",
        "notifications",
        "documents",
        "households",
        "domestic",
    },
    "tenant": {
        "invoices",
        "payments",
        "visitors",
        "complaints",
        "facilities",
        "bookings",
        "vehicles",
        "notices",
        "notifications",
        "documents",
        "households",
        "domestic",
    },
}


def allowed(user, module, action="view"):
    if not user.is_authenticated:
        return False
    if user.role == "platform_admin":
        return False  # platform accesses explicit support context only
    if user.role == "society_admin":
        return True
    if module == "approvals" and action == "view":
        return True  # Non-reviewers are scoped to their own requests.
    key = module + "." + action
    if key in user.denials:
        return False
    if key in user.grants and module not in {"users", "audit", "approvals"}:
        return True
    if module not in ROLE_MODULES.get(user.role, set()):
        return False
    if action == "view":
        return True
    if module == "approvals" and action == "approve" and user.role == "manager":
        return True  # The service checks the current configured review stage.
    if user.role in RESIDENT_ROLES:
        return action == "create" and module in {
            "visitors",
            "complaints",
            "bookings",
            "vehicles",
            "documents",
            "households",
            "domestic",
        }
    if user.role == "guard":
        return (module == "visitors" and action in {"gate", "create"}) or (
            module == "incidents" and action == "create"
        )
    if module in {"properties", "residents", "audit", "notifications"}:
        return False
    if action in {"reverse", "cancel", "approve"}:
        return False
    return True
