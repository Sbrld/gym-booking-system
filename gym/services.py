"""Business logic of the Gym Booking System (port of the Flask functions, now on the Django ORM).

Every function returns (ok, message) like in the Flask version, so the views stay thin.
Money is Decimal everywhere; every write that touches balance / bookings / payments runs in
transaction.atomic() (BEGIN IMMEDIATE on SQLite, see settings.DATABASES).
"""
import math
import re
import secrets
from datetime import datetime, time as dtime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.db import IntegrityError, transaction
from django.db.models import Case, Count, F, FloatField, Q, Sum, When
from django.db.models.functions import Cast, Round
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import ngettext

from accounts.models import Member, MembershipStatus, PasswordReset, Role
from .audit import log_action
from .constants import (
    DEFAULT_MEMBER_BALANCE, DEFAULT_SESSION_PRICE, LATE_CANCEL_HOURS, LATE_CANCEL_REFUND_RATE,
    LOCKOUT_MINUTES, MAX_LOGIN_ATTEMPTS, MIN_PASSWORD, RESET_TOKEN_MINUTES,
)
from .models import AuditLog, Booking, BookingStatus, Payment, PaymentStatus, TrainingSession

CENT = Decimal("0.01")


def _status_word(v):
    return _("active") if v == "active" else _("expired")


def _role_word(v):
    return _("admin") if v == "admin" else _("member")

_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _csv_safe(val):
    """Neutralize CSV/Excel formula injection by prefixing dangerous leading characters with '."""
    if val is None:
        return ""
    text = str(val)
    if text and text[0] in _CSV_FORMULA_PREFIXES:
        return f"'{text}"
    return text


def money(value):
    """Any number -> Decimal with 2 places (half-up, like round() on money)."""
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def _parse_decimal(value):
    """Decimal, or None if the text is not a number. NaN / Infinity are returned (callers reject them)."""
    try:
        return Decimal(str(value).strip())
    except (InvalidOperation, ValueError, TypeError):
        return None


# =====================================================================
# AUTHENTICATION, REGISTRATION, PASSWORD RESET
# =====================================================================
def check_password_strength(password):
    """Password rules: at least MIN_PASSWORD characters, one letter and one digit.
    Returns None if the password is fine, otherwise the error message."""
    password = password or ""
    if len(password) < MIN_PASSWORD:
        return _("Password must be at least %(n)s characters.") % {"n": MIN_PASSWORD}
    if not re.search(r"[A-Za-z]", password):
        return "Password must contain at least one letter."
    if not re.search(r"\d", password):
        return "Password must contain at least one digit."
    return None


def lockout_message():
    return _("Too many failed login attempts. Account locked for "
             "%(n)s minutes.") % {"n": LOCKOUT_MINUTES}


def authenticate_with_status(email, password):
    """5-attempt / 15-minute lockout. Returns (member | None, error_message | None)."""
    norm_email = (email or "").strip().lower()
    m = Member.objects.filter(email=norm_email).first()
    if m is None:
        return None, _("Wrong email or password.")

    now = timezone.now()
    if m.locked_until and m.locked_until > now:
        mins_left = max(1, math.ceil((m.locked_until - now).total_seconds() / 60))
        return None, _("Account is locked due to too many failed login attempts. "
                       "Try again in %(n)s minute(s).") % {"n": mins_left}

    if m.has_usable_password() and m.check_password(password or ""):
        if m.failed_attempts > 0 or m.locked_until:
            m.failed_attempts = 0
            m.locked_until = None
            m.save(update_fields=["failed_attempts", "locked_until"])
        return m, None

    m.failed_attempts += 1
    if m.failed_attempts >= MAX_LOGIN_ATTEMPTS:
        m.locked_until = now + timedelta(minutes=LOCKOUT_MINUTES)
        m.save(update_fields=["failed_attempts", "locked_until"])
        return None, lockout_message()
    m.save(update_fields=["failed_attempts"])
    return None, _("Wrong email or password.")


def authenticate(email, password):
    member, _err = authenticate_with_status(email, password)
    return member


def register_member(name, email, password):
    name = (name or "").strip()
    email = (email or "").strip().lower()
    if not name:
        return False, _("Name is required.")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return False, _("Please enter a valid email address.")
    weak = check_password_strength(password)
    if weak:
        return False, weak
    if Member.objects.filter(email=email).exists():
        return False, _("An account with this email already exists.")
    try:
        with transaction.atomic():
            Member.objects.create_user(
                email=email, name=name, password=password,
                membership_status=MembershipStatus.ACTIVE, balance=DEFAULT_MEMBER_BALANCE)
    except IntegrityError:
        return False, _("An account with this email already exists.")
    return True, _("Account created. You can log in now.")


def create_password_reset(email):
    """Single-use token valid for 30 minutes. Returns (ok, token | None, message)."""
    norm_email = (email or "").strip().lower()
    if not norm_email:
        return False, None, _("Please enter your email address.")
    m = Member.objects.filter(email=norm_email).first()
    if m is None:
        return False, None, _("If an account with that email exists, a reset link has been generated.")
    token = secrets.token_urlsafe(32)
    PasswordReset.objects.create(
        token=token, member=m, expires_at=timezone.now() + timedelta(minutes=RESET_TOKEN_MINUTES))
    return True, token, _("Password reset link generated (valid for %(n)s minutes).") % {"n": RESET_TOKEN_MINUTES}


def validate_reset_token(token):
    """Returns (PasswordReset | None, error_message | None)."""
    if not token:
        return None, _("Invalid password reset link.")
    row = PasswordReset.objects.select_related("member").filter(token=token).first()
    if row is None:
        return None, _("Invalid password reset link.")
    if row.used:
        return None, _("This password reset link has already been used.")
    if row.expires_at <= timezone.now():
        return None, _("This password reset link has expired. Please request a new one.")
    return row, None


def reset_password_with_token(token, new_password):
    row, err = validate_reset_token(token)
    if err:
        return False, err
    weak = check_password_strength(new_password)
    if weak:
        return False, weak
    with transaction.atomic():
        # re-check inside the write transaction: a token must not be used twice
        cur = PasswordReset.objects.select_for_update().filter(token=token).first()
        if cur is None or cur.used or cur.expires_at <= timezone.now():
            return False, _("This password reset link is no longer valid.")
        member = Member.objects.select_for_update().get(pk=cur.member_id)
        member.set_password(new_password)
        member.failed_attempts = 0
        member.locked_until = None
        member.save(update_fields=["password", "failed_attempts", "locked_until"])
        cur.used = True
        cur.save(update_fields=["used"])
    return True, _("Password updated successfully. You can log in now.")


# =====================================================================
# TRAININGS (admin) AND MEMBERS (RBAC)
# =====================================================================
def _check_session_fields(title, trainer, date, time, capacity, price=DEFAULT_SESSION_PRICE):
    """Returns (fields_dict, None) or (None, error_message)."""
    title, trainer = (title or "").strip(), (trainer or "").strip()
    if not title or not trainer:
        return None, _("Title and trainer are required.")
    try:
        d = datetime.strptime(date, "%Y-%m-%d").date()
        t = datetime.strptime(time, "%H:%M").time()
    except (ValueError, TypeError):
        return None, _("Date must be YYYY-MM-DD and time must be HH:MM.")
    try:
        cap = int(capacity)
    except (ValueError, TypeError):
        return None, _("Capacity must be a whole number.")
    if cap <= 0:
        return None, _("Capacity must be greater than 0.")
    if cap > 100000:
        return None, _("Capacity is too large.")
    p = _parse_decimal(price)
    if p is None:
        return None, _("Price must be a valid number.")
    if not p.is_finite() or p < 0:
        return None, _("Price must be 0 or greater.")
    if p > Decimal("100000"):
        return None, _("Price is too large.")
    return {"title": title, "trainer": trainer, "session_date": d, "start_time": t,
            "capacity": cap, "price": money(p)}, None


def create_session(title, trainer, date, time, capacity, price=DEFAULT_SESSION_PRICE):
    fields, err = _check_session_fields(title, trainer, date, time, capacity, price)
    if err:
        return False, err
    TrainingSession.objects.create(**fields)
    return True, _("Training created: %(title)s ($%(price)s).") % {"title": fields["title"], "price": f"{fields['price']:.2f}"}


def update_session(session_id, title, trainer, date, time, capacity, price=None):
    existing = TrainingSession.objects.filter(pk=session_id).first()
    if existing is None:
        return False, _("Training not found.")
    effective_price = existing.price if price in (None, "") else price
    fields, err = _check_session_fields(title, trainer, date, time, capacity, effective_price)
    if err:
        return False, err
    taken = Booking.objects.filter(session=existing, status=BookingStatus.CONFIRMED).count()
    if fields["capacity"] < taken:
        return False, _("Capacity cannot be lower than the %(n)s bookings already confirmed.") % {"n": taken}
    for key, value in fields.items():
        setattr(existing, key, value)
    existing.save()
    return True, _("Training updated: %(title)s.") % {"title": fields["title"]}


def delete_session(session_id):
    row = TrainingSession.objects.filter(pk=session_id).first()
    if row is None:
        return False, _("Training not found.")
    title = row.title
    row.delete()  # bookings are removed by ON DELETE CASCADE; payments stay (history)
    return True, _("Training deleted: %(title)s (and its bookings).") % {"title": title}


def get_all_members():
    return list(Member.objects.order_by("id"))


def toggle_member_status(target_member_id):
    m = Member.objects.filter(pk=target_member_id).first()
    if m is None:
        return False, _("Member not found.")
    m.membership_status = (MembershipStatus.EXPIRED if m.membership_status == MembershipStatus.ACTIVE
                           else MembershipStatus.ACTIVE)
    m.save(update_fields=["membership_status"])
    return True, _("Updated %(name)s's membership status to %(status)s.") % {"name": m.name, "status": _status_word(m.membership_status)}


def toggle_member_role(actor_member_id, target_member_id):
    with transaction.atomic():
        m = Member.objects.filter(pk=target_member_id).first()
        if m is None:
            return False, _("Member not found.")
        if m.role == Role.ADMIN:
            if Member.objects.filter(role=Role.ADMIN).count() <= 1:
                if actor_member_id == target_member_id:
                    return False, _("You cannot demote yourself because you are the last admin.")
                return False, _("Cannot demote the last admin.")
            m.role = Role.MEMBER
        else:
            m.role = Role.ADMIN
        m.save(update_fields=["role"])
    return True, _("Updated %(name)s's role to %(role)s.") % {"name": m.name, "role": _role_word(m.role)}


def unlock_member(target_member_id):
    """Admin unlocks an account: clears the lockout and the failed-attempts counter."""
    with transaction.atomic():
        m = Member.objects.select_for_update().filter(pk=target_member_id).first()
        if m is None:
            return False, _("Member not found.")
        if not m.is_locked and m.failed_attempts == 0:
            return False, _("%(name)s's account is not locked.") % {"name": m.name}
        m.failed_attempts = 0
        m.locked_until = None
        m.save(update_fields=["failed_attempts", "locked_until"])
    return True, _("Account unlocked: %(name)s.") % {"name": m.name}


# =====================================================================
# PAYMENTS & BALANCE
# =====================================================================
def topup_balance(member_id, amount):
    val = _parse_decimal(amount)
    if val is None:
        return False, _("Top-up amount must be a valid number.")
    if not val.is_finite() or val <= 0:
        return False, _("Top-up amount must be greater than 0.")
    if val > 10000:
        return False, _("Top-up amount cannot exceed $10,000 at once.")
    val = money(val)
    with transaction.atomic():
        m = Member.objects.select_for_update().filter(pk=member_id).first()
        if m is None:
            return False, _("Member not found.")
        new_balance = money(m.balance + val)
        if new_balance > Decimal("9999999"):
            return False, _("Balance limit reached.")
        m.balance = new_balance
        m.save(update_fields=["balance"])
    return True, _("Balance topped up by $%(val)s. New balance: $%(bal)s.") % {"val": f"{val:.2f}", "bal": f"{m.balance:.2f}"}


def _session_titles(session_ids):
    return {s.pk: s for s in TrainingSession.objects.filter(pk__in=set(session_ids))}


def get_member_payments(member_id):
    payments = list(Payment.objects.filter(member_id=member_id).order_by("-id"))
    sessions = _session_titles(p.session_id for p in payments)
    result = []
    for p in payments:
        s = sessions.get(p.session_id)
        result.append({
            "payment_id": p.pk, "member_id": p.member_id, "session_id": p.session_id,
            "amount": p.amount, "refund_amount": p.refund_amount, "status": p.status,
            "created_at": p.created_at, "refunded_at": p.refunded_at,
            "title": s.title if s else f"Deleted session #{p.session_id}",
        })
    return result


def get_payment_overview():
    refund_statuses = [PaymentStatus.REFUNDED, PaymentStatus.PARTIAL_REFUND]
    effective_refund = Case(
        When(status=PaymentStatus.REFUNDED, refund_amount=Decimal("0"), then=F("amount")),
        default=F("refund_amount"),
    )
    agg = Payment.objects.aggregate(
        paid_count=Count("id", filter=Q(status=PaymentStatus.PAID)),
        refunded_count=Count("id", filter=Q(status__in=refund_statuses)),
        paid_revenue=Sum("amount", filter=Q(status=PaymentStatus.PAID)),
        retained_revenue=Sum(F("amount") - F("refund_amount"), filter=Q(status=PaymentStatus.PARTIAL_REFUND)),
        total_refunded=Sum(effective_refund, filter=Q(status__in=refund_statuses)),
        gross_volume=Sum("amount"))
    summary = {
        "paid_count": agg["paid_count"] or 0,
        "refunded_count": agg["refunded_count"] or 0,
        "net_revenue": money((agg["paid_revenue"] or Decimal("0")) + (agg["retained_revenue"] or Decimal("0"))),
        "total_refunded": money(agg["total_refunded"] or Decimal("0")),
        "gross_volume": money(agg["gross_volume"] or Decimal("0")),
    }
    payments = list(Payment.objects.select_related("member").order_by("-id")[:50])
    sessions = _session_titles(p.session_id for p in payments)
    recent = [{
        "payment_id": p.pk, "amount": p.amount, "refund_amount": p.refund_amount,
        "status": p.status, "created_at": p.created_at,
        "refunded_at": p.refunded_at, "member_name": p.member.name, "member_email": p.member.email,
        "session_title": sessions[p.session_id].title if p.session_id in sessions
        else f"Deleted session #{p.session_id}",
    } for p in payments]
    return summary, recent


# =====================================================================
# BOOKING AND CANCELLATION (atomic payment / refund)
# =====================================================================
def cancel_deadline(sess):
    """Last moment for a cancellation with a FULL refund (LATE_CANCEL_HOURS before the start, local time).
    Later than that the team's late-cancellation rule applies (partial refund)."""
    return timezone.localtime(sess.starts_at - timedelta(hours=LATE_CANCEL_HOURS))


def book_session(member_id, session_id):
    """The booking flow: membership -> future -> not booked twice -> free place -> balance.
    Balance, booking and payment are written together or not at all. Returns (ok, message)."""
    try:
        with transaction.atomic():
            member = Member.objects.select_for_update().filter(pk=member_id).first()
            sess = TrainingSession.objects.filter(pk=session_id).first()
            if member is None or sess is None:
                return False, _("Member or session not found.")
            if member.membership_status != MembershipStatus.ACTIVE:
                return False, _("Your membership has expired. Please renew it to book sessions.")
            if sess.starts_at <= timezone.now():
                return False, _("This session has already started or finished.")
            if Booking.objects.filter(member=member, session=sess, status=BookingStatus.CONFIRMED).exists():
                return False, _("You are already registered for this session.")
            clash = (Booking.objects.select_related("session")
                     .filter(member=member, status=BookingStatus.CONFIRMED,
                             session__session_date=sess.session_date, session__start_time=sess.start_time)
                     .first())
            if clash is not None:
                return False, _("Time conflict: you already booked %(title)s on %(date)s at %(time)s.") % {
                    "title": clash.session.title, "date": sess.session_date, "time": f"{sess.start_time:%H:%M}"}
            taken = Booking.objects.filter(session=sess, status=BookingStatus.CONFIRMED).count()
            if taken >= sess.capacity:
                return False, _("Sorry, this session is full.")
            price, balance = money(sess.price), money(member.balance)
            if balance < price:
                return False, _("Insufficient balance ($%(bal)s available, $%(price)s required). "
                                "Please top up your balance.") % {"bal": f"{balance:.2f}", "price": f"{price:.2f}"}
            now = timezone.now()
            member.balance = money(balance - price)
            member.save(update_fields=["balance"])
            Booking.objects.create(member=member, session=sess, status=BookingStatus.CONFIRMED, booked_at=now)
            Payment.objects.create(member=member, session_id=sess.pk, amount=price,
                                   status=PaymentStatus.PAID, created_at=now)
    except IntegrityError:
        return False, _("Booking could not be saved. Please try again.")
    return True, _("Booked: %(title)s on %(date)s at %(time)s ($%(price)s paid).") % {
        "title": sess.title, "date": sess.session_date, "time": f"{sess.start_time:%H:%M}", "price": f"{price:.2f}"}


def is_late_cancellation(sess, now=None):
    """True when a future training starts in less than LATE_CANCEL_HOURS."""
    now = now or timezone.now()
    return now < sess.starts_at < now + timedelta(hours=LATE_CANCEL_HOURS)


def cancel_booking(member_id, booking_id, is_admin=False):
    """The Bookings row is DELETED (so the same person can book again); the Payments row becomes
    'refunded' (100% if >= 2h before start or admin) or 'partial_refund' (50% if < 2h member)."""
    with transaction.atomic():
        b = Booking.objects.select_related("session").filter(pk=booking_id).first()
        if b is None:
            return False, _("Booking not found.")
        if b.member_id != member_id and not is_admin:
            return False, _("You can only cancel your own bookings.")
        sess, owner_id = b.session, b.member_id
        now = timezone.now()
        if sess.starts_at <= now:
            return False, _("You cannot cancel a session that has already started or finished.")
        late_penalty = (not is_admin) and is_late_cancellation(sess, now=now)
        b.delete()
        payment = (Payment.objects.select_for_update()
                   .filter(member_id=owner_id, session_id=sess.pk, status=PaymentStatus.PAID)
                   .order_by("-id").first())
        refund_note = ""
        if payment is not None:
            if late_penalty:
                refund_amt = money(payment.amount * Decimal(str(LATE_CANCEL_REFUND_RATE)))
                new_status = PaymentStatus.PARTIAL_REFUND
            else:
                refund_amt = money(payment.amount)
                new_status = PaymentStatus.REFUNDED
            owner = Member.objects.select_for_update().get(pk=owner_id)
            owner.balance = money(owner.balance + refund_amt)
            owner.save(update_fields=["balance"])
            payment.refund_amount = refund_amt
            payment.status = new_status
            payment.refunded_at = now
            payment.save(update_fields=["refund_amount", "status", "refunded_at"])
            if late_penalty:
                pct = int(round(float(LATE_CANCEL_REFUND_RATE) * 100))
                refund_note = _(" ($%(amt)s refunded - %(pct)s%% late-cancellation refund)") % {"amt": f"{refund_amt:.2f}", "pct": pct}
            else:
                refund_note = _(" ($%(amt)s refunded)") % {"amt": f"{refund_amt:.2f}"}
    return True, _("Cancelled: %(title)s on %(date)s at %(time)s%(note)s.") % {
        "title": sess.title, "date": sess.session_date, "time": f"{sess.start_time:%H:%M}", "note": refund_note}


# =====================================================================
# SEARCH, OCCUPANCY, MY BOOKINGS
# =====================================================================
def _load_meta(taken, capacity):
    pct = min(100, round((taken / capacity) * 100)) if capacity > 0 else 0
    if taken >= capacity and capacity > 0:
        return pct, "high", _("Full")
    if pct >= 90:
        return pct, "high", _("High")
    if pct >= 60:
        return pct, "medium", _("Medium")
    return pct, "low", _("Low")


def search_sessions(query="", only_upcoming=False):
    """Trainings (with taken places, load, is_past ...) sorted by date and time."""
    q = (query or "").strip()
    qs = TrainingSession.objects.annotate(
        taken=Count("bookings", filter=Q(bookings__status=BookingStatus.CONFIRMED)))
    # Text match is done in Python with casefold(): SQLite's LIKE is case-insensitive
    # for ASCII only, so Cyrillic / Kazakh letters (e.g. "йога" vs "Йога") would not match.
    needle = q.casefold()
    now, result = timezone.now(), []
    for s in qs.order_by("session_date", "start_time", "id"):
        if needle and needle not in s.title.casefold() and needle not in s.trainer.casefold():
            continue
        s.is_past = s.starts_at <= now
        if only_upcoming and s.is_past:
            continue
        s.occupancy_pct, s.load_level, s.load_label = _load_meta(s.taken, s.capacity)
        s.badge = {"high": "red", "medium": "amber"}.get(s.load_level, "")
        s.left = s.capacity - s.taken
        s.is_full = s.taken >= s.capacity
        s.low_spots = s.left <= 1
        result.append(s)
    return result


def get_week_calendar(member_id, week_offset=0, only_upcoming=False):
    """Seven day columns (Monday-Sunday) with the trainings of one week, for the calendar view.
    Every training knows if the member booked it (s.mine) and if it can be booked right now."""
    week_offset = max(-52, min(52, week_offset))
    today = timezone.localdate()
    monday = today - timedelta(days=today.weekday()) + timedelta(weeks=week_offset)
    sunday = monday + timedelta(days=6)
    booked = set(Booking.objects.filter(member_id=member_id, status=BookingStatus.CONFIRMED)
                 .values_list("session_id", flat=True))
    days = [{"date": monday + timedelta(days=i), "is_today": monday + timedelta(days=i) == today,
             "sessions": []} for i in range(7)]
    for s in search_sessions("", only_upcoming):
        if monday <= s.session_date <= sunday:
            s.mine = s.pk in booked
            s.can_book = not s.is_past and not s.is_full and not s.mine
            days[(s.session_date - monday).days]["sessions"].append(s)
    return {"days": days, "monday": monday, "sunday": sunday, "offset": week_offset,
            "prev": week_offset - 1, "next": week_offset + 1}


def get_gym_occupancy():
    upcoming = search_sessions("", only_upcoming=True)
    total_booked = sum(s.taken for s in upcoming)
    total_capacity = sum(s.capacity for s in upcoming)
    overall_pct, overall_level, overall_label = _load_meta(total_booked, total_capacity)
    by_date_map = {}
    for s in upcoming:
        slot = by_date_map.setdefault(s.session_date.isoformat(), {
            "date": s.session_date.isoformat(), "booked": 0, "capacity": 0, "sessions": 0})
        slot["booked"] += s.taken
        slot["capacity"] += s.capacity
        slot["sessions"] += 1
    by_date = []
    for key in sorted(by_date_map):
        item = by_date_map[key]
        item["pct"], item["level"], item["label"] = _load_meta(item["booked"], item["capacity"])
        by_date.append(item)
    return {"total_booked": total_booked, "total_capacity": total_capacity,
            "overall_pct": overall_pct, "overall_level": overall_level, "overall_label": overall_label,
            "upcoming_sessions_count": len(upcoming), "by_date": by_date}


def get_member_bookings(member_id):
    now = timezone.now()
    rows = (Booking.objects.filter(member_id=member_id, status=BookingStatus.CONFIRMED)
            .select_related("session").order_by("session__session_date", "session__start_time"))
    return [{
        "booking_id": b.pk, "session_id": b.session_id, "booked_at": b.booked_at,
        "title": b.session.title, "trainer": b.session.trainer,
        "session_date": b.session.session_date, "start_time": b.session.start_time,
        "price": b.session.price, "is_past": b.session.starts_at <= now,
        "cancel_deadline": cancel_deadline(b.session),
        "is_late_cancel": is_late_cancellation(b.session, now=now),
    } for b in rows]


def get_all_bookings():
    """All confirmed bookings for the admin table, newest first."""
    return list(Booking.objects.select_related("member", "session").order_by("-booked_at", "-id"))


def _fmt_dt(dt):
    if dt is None:
        return ""
    return timezone.localtime(dt).strftime("%Y-%m-%d %H:%M:%S")


def get_payments_csv_rows():
    """Header + sanitized rows for /admin/export/payments.csv."""
    headers = [
        "payment_id", "member_name", "member_email", "session_id", "session_title",
        "amount", "refund_amount", "status", "created_at", "refunded_at",
    ]
    payments = list(Payment.objects.select_related("member").order_by("-id"))
    sessions = _session_titles(p.session_id for p in payments)
    rows = []
    for p in payments:
        s = sessions.get(p.session_id)
        title = s.title if s else f"Deleted session #{p.session_id}"
        rows.append([
            _csv_safe(p.pk),
            _csv_safe(p.member.name),
            _csv_safe(p.member.email),
            _csv_safe(p.session_id),
            _csv_safe(title),
            _csv_safe(f"{p.amount:.2f}"),
            _csv_safe(f"{p.refund_amount:.2f}"),
            _csv_safe(p.status),
            _csv_safe(_fmt_dt(p.created_at)),
            _csv_safe(_fmt_dt(p.refunded_at)),
        ])
    return headers, rows


def get_bookings_csv_rows():
    """Header + sanitized rows for /admin/export/bookings.csv."""
    headers = [
        "booking_id", "member_name", "member_email", "session_title",
        "session_date", "start_time", "status", "booked_at",
    ]
    bookings = Booking.objects.select_related("member", "session").order_by("-booked_at", "-id")
    rows = [
        [
            _csv_safe(b.pk),
            _csv_safe(b.member.name),
            _csv_safe(b.member.email),
            _csv_safe(b.session.title),
            _csv_safe(b.session.session_date.isoformat()),
            _csv_safe(b.session.start_time.strftime("%H:%M")),
            _csv_safe(b.status),
            _csv_safe(_fmt_dt(b.booked_at)),
        ]
        for b in bookings
    ]
    return headers, rows


def get_audit_csv_rows():
    """Header + sanitized rows for /admin/export/audit.csv."""
    headers = ["id", "created_at", "actor_id", "actor_name", "action", "target", "details"]
    entries = AuditLog.objects.order_by("-id")
    rows = [
        [
            _csv_safe(e.pk),
            _csv_safe(_fmt_dt(e.created_at)),
            _csv_safe(e.actor_id if e.actor_id is not None else ""),
            _csv_safe(e.actor_name),
            _csv_safe(e.action),
            _csv_safe(e.target),
            _csv_safe(e.details),
        ]
        for e in entries
    ]
    return headers, rows


# =====================================================================
# ADMIN ACTIONS WITH AUDIT LOG (log only when the action succeeded)
# =====================================================================
def _fmt(value):
    if isinstance(value, dtime):
        return value.strftime("%H:%M")
    if isinstance(value, Decimal):
        return f"{value:.2f}"
    return str(value)


def admin_create_session(actor, title, trainer, date, time, capacity, price=DEFAULT_SESSION_PRICE):
    ok, msg = create_session(title, trainer, date, time, capacity, price)
    if ok:
        log_action(actor, "session.create", (title or "").strip(), msg)
    return ok, msg


def admin_update_session(actor, session_id, title, trainer, date, time, capacity, price=None):
    old = TrainingSession.objects.filter(pk=session_id).first()
    ok, msg = update_session(session_id, title, trainer, date, time, capacity, price)
    if ok:
        new = TrainingSession.objects.get(pk=session_id)
        keys = ("title", "trainer", "session_date", "start_time", "capacity", "price")
        changes = [f"{k}: {_fmt(getattr(old, k))} -> {_fmt(getattr(new, k))}"
                   for k in keys if getattr(old, k) != getattr(new, k)]
        log_action(actor, "session.update", f"{new.title} (#{session_id})",
                   "; ".join(changes) or _("no field changed"))
    return ok, msg


def admin_delete_session(actor, session_id):
    row = TrainingSession.objects.filter(pk=session_id).first()
    n_bookings = Booking.objects.filter(session_id=session_id).count() if row else 0
    info = (row.title, row.session_date, row.start_time) if row else None
    ok, msg = delete_session(session_id)
    if ok:
        log_action(actor, "session.delete", f"{info[0]} (#{session_id})",
                   _("%(when)s, %(n)s booking(s) removed") % {"when": f"{info[1]} {_fmt(info[2])}", "n": n_bookings})
    return ok, msg


def admin_toggle_status(actor, member_id):
    m = Member.objects.filter(pk=member_id).first()
    ok, msg = toggle_member_status(member_id)
    if ok:
        log_action(actor, "member.status", f"{m.name} (#{member_id})", msg)
    return ok, msg


def admin_toggle_role(actor, member_id):
    m = Member.objects.filter(pk=member_id).first()
    ok, msg = toggle_member_role(actor.pk, member_id)
    if ok:
        log_action(actor, "member.role", f"{m.name} (#{member_id})", msg)
    return ok, msg


def admin_unlock_member(actor, member_id):
    m = Member.objects.filter(pk=member_id).first()
    ok, msg = unlock_member(member_id)
    if ok:
        log_action(actor, "member.unlock", f"{m.name} (#{member_id})", msg)
    return ok, msg


def describe_booking(booking_id):
    """Who owns a booking and what it is (read BEFORE the booking is cancelled)."""
    b = Booking.objects.select_related("member", "session").filter(pk=booking_id).first()
    if b is None:
        return None
    return {"member_id": b.member_id, "label": f"{b.member.name}: {b.session.title} {b.session.session_date}"}


def cancel_booking_audited(actor, booking_id, is_admin):
    """cancel_booking + a log row when an admin cancels somebody else's booking."""
    info = describe_booking(booking_id) if is_admin else None
    ok, msg = cancel_booking(actor.pk, booking_id, is_admin=is_admin)
    if ok and info and info["member_id"] != actor.pk:
        log_action(actor, "booking.cancel", info["label"], msg)
    return ok, msg


# =====================================================================
# STATISTICS (admin page /stats): every number is a JOIN + GROUP BY in the database
# =====================================================================
def get_stats():
    sessions = list(
        TrainingSession.objects
        .annotate(taken=Count("bookings", filter=Q(bookings__status=BookingStatus.CONFIRMED)))
        .annotate(load_pct=Round(Cast("taken", FloatField()) * 100.0 / Cast("capacity", FloatField())))
        .order_by("-load_pct", "session_date", "start_time"))
    for s in sessions:
        s.pct = int(s.load_pct)
        s.bar = min(s.pct, 100)
        s.fill = "fill-high" if s.pct >= 90 else ("fill-medium" if s.pct >= 60 else "fill-low")
    trainers = list(
        TrainingSession.objects.values("trainer")
        .annotate(sessions=Count("id", distinct=True),
                  bookings=Count("bookings", filter=Q(bookings__status=BookingStatus.CONFIRMED)))
        .order_by("-bookings", "trainer"))
    idle_members = list(
        Member.objects
        .annotate(n=Count("bookings", filter=Q(bookings__status=BookingStatus.CONFIRMED)))
        .filter(n=0).order_by("name"))
    totals = {
        "members": Member.objects.count(),
        "sessions": len(sessions),
        "bookings": sum(s.taken for s in sessions),
        "avg_load": round(sum(s.load_pct for s in sessions) / len(sessions)) if sessions else 0,
    }
    return {"sessions": sessions[:12], "trainers": trainers, "idle_members": idle_members, "totals": totals}


# =====================================================================
# CLUB OCCUPANCY CHART (main page)
#   Estimated from confirmed bookings, like "popular times": for every weekday and hour we count the
#   booked people and divide by CLUB_CAPACITY (people the club holds at once = 100%).
# =====================================================================
CLUB_OPEN, CLUB_CLOSE = 6, 24  # working hours -> columns 6:00 ... 23:00
CLUB_CAPACITY = 50             # people the club holds at once = 10 segments (100%)
SESSION_HOURS = 1              # every session is assumed to last 1 hour
LOAD_STEPS = 10                # a column has 10 segments


def load_label(level):
    if level >= 7:
        return _("High")
    if level >= 4:
        return _("Medium")
    if level >= 1:
        return _("Low")
    return _("No bookings")


def get_club_load(now=None, club_capacity=None):
    """Data for the chart: levels[weekday 0=Mon][hour index] = 0..10."""
    now = now or timezone.localtime()
    cap = club_capacity or CLUB_CAPACITY
    hours = list(range(CLUB_OPEN, CLUB_CLOSE))
    people = [[0.0] * len(hours) for _ in range(7)]
    dates = [set() for _ in range(7)]
    rows = (TrainingSession.objects
            .annotate(taken=Count("bookings", filter=Q(bookings__status=BookingStatus.CONFIRMED)))
            .values_list("session_date", "start_time", "taken"))
    for d, t, taken in rows:
        wd = d.weekday()
        dates[wd].add(d)
        start = t.hour * 60 + t.minute
        end = start + SESSION_HOURS * 60
        for i, hour in enumerate(hours):  # the session occupies every hour it overlaps
            if start < (hour + 1) * 60 and end > hour * 60:
                people[wd][i] += taken
    for wd in range(7):  # average over the dates of that weekday, so one busy date does not rule
        if dates[wd]:
            people[wd] = [p / len(dates[wd]) for p in people[wd]]
    levels = [[0 if p == 0 else max(1, min(LOAD_STEPS, round(LOAD_STEPS * p / cap))) for p in row]
              for row in people]
    i_now = now.hour - CLUB_OPEN
    in_hours = 0 <= i_now < len(hours)
    now_level = levels[now.weekday()][i_now] if in_hours else 0
    return {
        "hours": hours, "close": CLUB_CLOSE, "steps": LOAD_STEPS, "today": now.weekday(),
        "capacity": cap, "levels": levels,
        "labels": [[load_label(lv) for lv in row] for row in levels],
        "people": [[round(p, 1) for p in row] for row in people],
        "now_level": now_level,
        "now_segments": [i < now_level for i in range(LOAD_STEPS)],
        "now_label": load_label(now_level) if in_hours else _("Closed"),
    }
