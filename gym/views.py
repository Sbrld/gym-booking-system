"""Views (port of the Flask routes). The URL paths are the same as in the Flask version."""
import csv
import io
import re
import subprocess
import sys
from collections import OrderedDict

from django.conf import settings
from django.contrib import messages
from django.utils.translation import gettext as _
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from accounts.models import Member
from . import services as svc
from .services import _csv_safe  # re-exported for convenience/testing
from .audit import AUDIT_KINDS, get_audit_log, get_audit_summary, log_action
from .constants import DEFAULT_SESSION_PRICE, LATE_CANCEL_HOURS, MIN_PASSWORD, RESET_TOKEN_MINUTES


def flash(request, ok, msg):
    (messages.success if ok else messages.error)(request, msg)


def to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def admin_required(view):
    """Logged in AND role == admin; everybody else is sent back to the main page."""
    from functools import wraps

    @login_required
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_admin:
            messages.error(request, _("Access denied."))
            return redirect("index")
        return view(request, *args, **kwargs)
    return wrapper


# ---------- authentication & password reset ----------
def login_view(request):
    if request.method == "POST":
        email = request.POST.get("email", "")
        m, err = svc.authenticate_with_status(email, request.POST.get("password", ""))
        if m:
            login(request, m)
            if m.is_admin:
                log_action(m, "auth.admin_login", m.email, _("Admin signed in"))
            return redirect("index")
        if err and err == svc.lockout_message():
            log_action(None, "security.lockout", email.strip().lower(), err)
        flash(request, False, err or _("Wrong email or password."))
    return render(request, "login.html")


def register_view(request):
    name = email = ""
    if request.method == "POST":
        name, email = request.POST.get("name", ""), request.POST.get("email", "")
        ok, msg = svc.register_member(name, email, request.POST.get("password", ""))
        flash(request, ok, msg)
        if ok:
            return redirect("login")
    return render(request, "register.html", {"name": name, "email": email, "min_password": MIN_PASSWORD})


def forgot_password_view(request):
    email, reset_url = "", None
    if request.method == "POST":
        email = request.POST.get("email", "").strip()
        ok, token, msg = svc.create_password_reset(email)
        flash(request, ok, msg)
        if token:  # no SMTP in the demo: the link is shown on the page
            reset_url = request.build_absolute_uri(reverse("reset_password", args=[token]))
    return render(request, "forgot_password.html",
                  {"email": email, "reset_url": reset_url, "reset_minutes": RESET_TOKEN_MINUTES})


def reset_password_view(request, token):
    row, err = svc.validate_reset_token(token)
    if err:
        flash(request, False, err)
        return render(request, "reset_password.html", {"valid_token": False, "token": token})
    if request.method == "POST":
        ok, msg = svc.reset_password_with_token(token, request.POST.get("password", ""))
        flash(request, ok, msg)
        if ok:
            return redirect("login")
    return render(request, "reset_password.html", {
        "valid_token": True, "token": token, "reset_email": row.member.email, "min_password": MIN_PASSWORD})


def logout_view(request):
    logout(request)
    return redirect("login")


# ---------- main page ----------
@login_required
def index(request):
    user = request.user
    q = request.GET.get("q", "").strip()
    first_visit = "q" not in request.GET and "upcoming" not in request.GET
    upcoming = True if first_visit else request.GET.get("upcoming") == "1"
    my_bookings = svc.get_member_bookings(user.pk)
    return render(request, "index.html", {
        "q": q, "upcoming": upcoming, "sessions": svc.search_sessions(q, upcoming),
        "my_bookings": my_bookings, "my_payments": svc.get_member_payments(user.pk),
        "occupancy": svc.get_gym_occupancy(),
        "booked_ids": {b["session_id"] for b in my_bookings},
        "upcoming_count": sum(1 for b in my_bookings if not b["is_past"]),
        "club_load": svc.get_club_load(),
        "calendar": svc.get_week_calendar(user.pk, to_int(request.GET.get("week")) or 0, upcoming),
        "late_cancel_hours": LATE_CANCEL_HOURS,
    })


@require_POST
@login_required
def topup(request):
    ok, msg = svc.topup_balance(request.user.pk, request.POST.get("amount"))
    flash(request, ok, msg)
    return redirect("index")


@require_POST
@login_required
def book(request):
    ok, msg = svc.book_session(request.user.pk, to_int(request.POST.get("session_id")))
    flash(request, ok, msg)
    return redirect("index")


@require_POST
@login_required
def cancel(request):
    user = request.user
    ok, msg = svc.cancel_booking_audited(user, to_int(request.POST.get("booking_id")), user.is_admin)
    flash(request, ok, msg)
    if user.is_admin and request.POST.get("next") == "admin":
        return redirect("admin_dashboard")
    return redirect("index")


# ---------- admin ----------
@admin_required
def admin_dashboard(request):
    pay_summary, recent_payments = svc.get_payment_overview()
    return render(request, "admin_dashboard.html", {
        "sessions": svc.search_sessions(), "bookings": svc.get_all_bookings(),
        "members": svc.get_all_members(), "occupancy": svc.get_gym_occupancy(),
        "club_load": svc.get_club_load(), "recent_audit": get_audit_log(limit=5),
        "pay_summary": pay_summary, "recent_payments": recent_payments,
    })


@require_POST
@admin_required
def admin_session_create(request):
    f = request.POST
    ok, msg = svc.admin_create_session(
        request.user, f.get("title"), f.get("trainer"), f.get("session_date"), f.get("start_time"),
        f.get("capacity"), f.get("price", DEFAULT_SESSION_PRICE))
    flash(request, ok, msg)
    return redirect("admin_dashboard")


@require_POST
@admin_required
def admin_session_update(request):
    f = request.POST
    ok, msg = svc.admin_update_session(
        request.user, to_int(f.get("session_id")), f.get("title"), f.get("trainer"),
        f.get("session_date"), f.get("start_time"), f.get("capacity"), f.get("price"))
    flash(request, ok, msg)
    return redirect("admin_dashboard")


@require_POST
@admin_required
def admin_session_delete(request):
    ok, msg = svc.admin_delete_session(request.user, to_int(request.POST.get("session_id")))
    flash(request, ok, msg)
    return redirect("admin_dashboard")


@require_POST
@admin_required
def admin_member_toggle_status(request):
    ok, msg = svc.admin_toggle_status(request.user, to_int(request.POST.get("member_id")))
    flash(request, ok, msg)
    return redirect("admin_dashboard")


@require_POST
@admin_required
def admin_member_toggle_role(request):
    ok, msg = svc.admin_toggle_role(request.user, to_int(request.POST.get("member_id")))
    flash(request, ok, msg)
    return redirect("admin_dashboard")


@require_POST
@admin_required
def admin_member_unlock(request):
    ok, msg = svc.admin_unlock_member(request.user, to_int(request.POST.get("member_id")))
    flash(request, ok, msg)
    return redirect("admin_dashboard")


@admin_required
def stats_view(request):
    return render(request, "stats.html", svc.get_stats())


@admin_required
def audit_log_view(request):
    kind = request.GET.get("type", "")
    q = request.GET.get("q", "").strip()
    limit = to_int(request.GET.get("limit")) or 100
    limit = limit if limit in (50, 100, 200) else 100
    return render(request, "audit_log.html", {
        "entries": get_audit_log(kind, q, limit), "summary": get_audit_summary(),
        "kinds": list(AUDIT_KINDS.items()), "kind": kind, "q": q, "limit": limit,
        "limit_options": (50, 100, 200)})


def _csv_response(filename, headers, rows):
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(headers)
    writer.writerows(rows)
    response = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


@require_GET
@admin_required
def admin_export_payments_csv(request):
    headers, rows = svc.get_payments_csv_rows()
    return _csv_response("payments.csv", headers, rows)


@require_GET
@admin_required
def admin_export_bookings_csv(request):
    headers, rows = svc.get_bookings_csv_rows()
    return _csv_response("bookings.csv", headers, rows)


@require_GET
@admin_required
def admin_export_audit_csv(request):
    headers, rows = svc.get_audit_csv_rows()
    return _csv_response("audit.csv", headers, rows)


# ---------- tests page ----------
_TEST_LINE = re.compile(r"^(\w+) \(([\w.]+)\)(?:\n(.+?))? \.\.\. (ok|FAIL|ERROR|skipped.*)$", re.M)


@admin_required
def tests_view(request):
    """Runs `manage.py test` in a separate process (own in-memory test database, so the real
    gym.db is never touched) and shows the result grouped by test class. Admin only."""
    proc = None
    try:
        proc = subprocess.run(
            [sys.executable, "-W", "ignore::UserWarning", "manage.py", "test", "-v", "2", "--noinput"],
            cwd=settings.BASE_DIR, capture_output=True, text=True, timeout=240)
        output = (proc.stdout or "") + "\n" + (proc.stderr or "")
    except subprocess.TimeoutExpired:
        output = "Timed out after 240 seconds."
    groups = OrderedDict()
    for name, path, doc, result in _TEST_LINE.findall(output):
        group = path.rsplit(".", 1)[0]  # module.Class
        groups.setdefault(group, []).append(
            {"name": name, "doc": doc, "ok": result.startswith(("ok", "skipped")), "result": result})
    group_list = [{"title": g, "results": r, "passed": sum(1 for x in r if x["ok"])} for g, r in groups.items()]
    total = sum(len(g["results"]) for g in group_list)
    passed = sum(g["passed"] for g in group_list)
    rc_failed = getattr(proc, "returncode", 0) != 0
    summary = output.strip().splitlines()[-1] if output.strip() else ""
    return render(request, "tests.html", {
        "groups": group_list, "total": total, "passed": passed, "summary": summary,
        "failed_output": output if (rc_failed or passed != total or not total) else ""})
