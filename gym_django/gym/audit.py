<<<<<<< HEAD
"""Admin audit log helpers (port of Iskander's audit code)."""
from datetime import timedelta

from django.db.models import Count, Q, Value
from django.db.models.functions import StrIndex, Substr
from django.utils import timezone

from .models import AuditLog

AUDIT_KINDS = {  # action prefix -> name of the filter on the audit page
    "session": "Trainings", "member": "Members", "booking": "Bookings",
    "auth": "Sign-ins", "security": "Security alerts", "system": "System",
}
AUDIT_ACTIONS = {  # action -> (human text, badge colour class)
    "session.create": ("Created training", ""),
    "session.update": ("Changed training", "blue"),
    "session.delete": ("Deleted training", "red"),
    "member.status": ("Changed membership", "amber"),
    "member.role": ("Changed role", "amber"),
    "booking.cancel": ("Cancelled a booking", "red"),
    "auth.admin_login": ("Admin sign-in", "grey"),
    "security.lockout": ("Account locked", "red"),
    "system.seed": ("Demo data loaded", "grey"),
}

=======
from .models import AuditLog

>>>>>>> bd48b198742cb3ba20c14b37ba085d8350734f65

def log_action(actor, action, target="", details=""):
    """Append one row to AuditLog. actor is a Member, or None for the system."""
    return AuditLog.objects.create(
        actor_id=actor.pk if actor is not None else None,
        actor_name=actor.name if actor is not None else "system",
        action=action, target=target, details=details)
<<<<<<< HEAD


def get_audit_log(kind="", q="", limit=100):
    """Newest first. kind = prefix from AUDIT_KINDS ('' = all), q = text searched in admin/target/details."""
    qs = AuditLog.objects.all()
    if kind in AUDIT_KINDS:
        qs = qs.filter(action__startswith=f"{kind}.")
    q = (q or "").strip()
    if q:
        qs = qs.filter(Q(actor_name__icontains=q) | Q(target__icontains=q) | Q(details__icontains=q))
    rows = list(qs.order_by("-id")[:max(1, int(limit))])
    for e in rows:  # human text + badge colour for the template (DTL cannot call dict.get(a, b))
        e.label, e.badge = AUDIT_ACTIONS.get(e.action, (e.action, "grey"))
    return rows


def get_audit_summary():
    since = timezone.now() - timedelta(hours=24)
    top = (AuditLog.objects.values("actor_name").annotate(n=Count("id"))
           .order_by("-n", "actor_name").first())
    by_kind = (AuditLog.objects
               .annotate(kind=Substr("action", 1, StrIndex("action", Value(".")) - 1))
               .values("kind").annotate(n=Count("id")).order_by("-n", "kind"))
    return {
        "total": AuditLog.objects.count(),
        "last_24h": AuditLog.objects.filter(created_at__gte=since).count(),
        "top_actor": top,
        "by_kind": [{"kind": r["kind"], "label": AUDIT_KINDS.get(r["kind"], r["kind"]), "n": r["n"]}
                    for r in by_kind],
    }
=======
>>>>>>> bd48b198742cb3ba20c14b37ba085d8350734f65
