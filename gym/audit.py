"""Admin audit log helpers (port of Iskander's audit code)."""
from datetime import timedelta

from django.db.models import Count, Q, Value
from django.db.models.functions import StrIndex, Substr
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .models import AuditLog

AUDIT_KINDS = {  # action prefix -> name of the filter on the audit page
    "session": _("Trainings"), "member": _("Members"), "booking": _("Bookings"),
    "auth": _("Sign-ins"), "security": _("Security alerts"), "system": _("System"),
}
AUDIT_ACTIONS = {  # action -> (human text, badge colour class)
    "session.create": (_("Created training"), ""),
    "session.update": (_("Changed training"), "blue"),
    "session.delete": (_("Deleted training"), "red"),
    "member.status": (_("Changed membership"), "amber"),
    "member.role": (_("Changed role"), "amber"),
    "member.unlock": (_("Unlocked account"), "blue"),
    "booking.cancel": (_("Cancelled a booking"), "red"),
    "auth.admin_login": (_("Admin sign-in"), "grey"),
    "security.lockout": (_("Account locked"), "red"),
    "system.seed": (_("Demo data loaded"), "grey"),
}


def log_action(actor, action, target="", details=""):
    """Append one row to AuditLog. actor is a Member, or None for the system."""
    return AuditLog.objects.create(
        actor_id=actor.pk if actor is not None else None,
        actor_name=actor.name if actor is not None else "system",
        action=action, target=target, details=details)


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
