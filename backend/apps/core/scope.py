from django.db.models import Q
from django.utils import timezone

from apps.residents.models import Resident

from .permissions import RESIDENT_ROLES


def property_ids(user):
    return Resident.objects.filter(
        user=user, status="approved", move_out__isnull=True
    ).values_list("property_id", flat=True)


def scoped(request, module):
    from .registry import REGISTRY

    model = REGISTRY[module]
    qs = (
        model.objects.filter(society=request.society)
        if request.society
        else model.objects.none()
    )
    if module == "users":
        qs = qs.exclude(role="platform_admin")
    if module == "approvals" and request.user.role not in {"society_admin", "manager"}:
        qs = qs.filter(requester=request.user)
    if module == "notices" and request.user.role != "society_admin":
        from apps.properties.models import Structure, Property

        structures = set(
            Property.objects.filter(pk__in=property_ids(request.user)).values_list(
                "structure_id", flat=True
            )
        ) - {None}
        frontier = structures.copy()
        while frontier:
            parents = set(
                Structure.objects.filter(
                    society=request.society, pk__in=frontier
                ).values_list("parent_id", flat=True)
            ) - {None}
            frontier = parents - structures
            structures |= parents
        qs = (
            qs.filter(Q(target_role="") | Q(target_role=request.user.role))
            .filter(Q(target_user__isnull=True) | Q(target_user=request.user))
            .filter(
                Q(target_structure__isnull=True) | Q(target_structure_id__in=structures)
            )
            .filter(publish_at__lte=timezone.now())
            .filter(Q(expires__isnull=True) | Q(expires__gt=timezone.now()))
        )
    if request.user.role in RESIDENT_ROLES:
        ids = property_ids(request.user)
        if module in {"invoices", "vehicles", "domestic"}:
            qs = qs.filter(property_id__in=ids)
        elif module == "payments":
            qs = qs.filter(invoice__property_id__in=ids)
        elif module == "households":
            qs = qs.filter(resident__user=request.user)
        elif module == "visitors":
            qs = qs.filter(host=request.user)
        elif module == "complaints":
            qs = qs.filter(reporter=request.user)
        elif module == "bookings":
            qs = qs.filter(resident=request.user)
        elif module == "documents":
            qs = qs.filter(owner=request.user)
        elif module == "notices":
            qs = qs.filter(
                Q(target_role="") | Q(target_role=request.user.role),
                publish_at__lte=timezone.now(),
            ).filter(Q(expires__isnull=True) | Q(expires__gt=timezone.now()))
        elif module in {"facilities", "approvals"}:
            pass
        elif module == "notifications":
            qs = qs.filter(recipient=request.user)
        else:
            qs = qs.none()
    if request.user.role == "staff" and module == "complaints":
        qs = qs.filter(assigned_to=request.user)
    if module == "notifications":
        qs = qs.filter(recipient=request.user)
    return qs
