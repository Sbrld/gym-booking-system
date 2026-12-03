"""Security, RBAC, CSV export, formula-injection, XSS, CSRF, and boundary-value test suite.

Covers:
  - Strict CSRF enforcement (Client(enforce_csrf_checks=True)) across all POST endpoints
  - Reflected & stored XSS auto-escaping across member and admin views
  - RBAC and HTTP method restrictions on /admin/export/*.csv
  - CSV/Excel formula injection neutralization (_csv_safe and live CSV downloads)
  - Boundary-value analysis (money, capacity, calendar dates, times, non-integer IDs)
  - 2-hour late-cancellation refund policy (< 2h member = 50%, >= 2h = 100%, admin < 2h = 100%)
  - Database CHECK constraints & concurrency/double-cancel idempotency
"""
import csv
import io
import os
import re
import sqlite3
import subprocess
import tempfile
import threading
from datetime import time, timedelta
from decimal import Decimal
from unittest import mock

from django.contrib.admin.sites import AdminSite
from django.core.management import call_command
from django.db import IntegrityError, connections, transaction
from django.test import Client, TransactionTestCase
from django.utils import timezone

from accounts.models import Member, PasswordReset, Role
from gym import services as svc
from gym.admin import AuditLogAdmin
from gym.audit import log_action
from gym.constants import LATE_CANCEL_HOURS, LATE_CANCEL_REFUND_RATE
from gym.models import AuditLog, Booking, Payment, PaymentStatus, TrainingSession
from gym.seed import seed_db
from gym.views import _csv_safe
from .base import GymTestCase


class SecurityAndNegativeTests(GymTestCase):
    """Comprehensive security, negative, and boundary-value tests (G_SECURITY)."""

    @staticmethod
    def _extract_csrf(html):
        match = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', html)
        return match.group(1) if match else None

    def _csrf_login(self, client, email, password="1234"):
        page = client.get("/login")
        token = self._extract_csrf(self.text(page))
        self.assertIsNotNone(token)
        resp = client.post("/login", {"csrfmiddlewaretoken": token, "email": email, "password": password})
        self.assertEqual(resp.status_code, 302)
        return token

    # ---------------- 1. Strict CSRF Enforcement on EVERY POST Route ----------------
    def test_strict_csrf_enforced_on_all_unauthenticated_post_routes(self):
        """Missing or invalid CSRF tokens return 403 on login, register, forgot-password, reset-password."""
        ok, reset_token, _ = svc.create_password_reset("adil@kbtu.kz")
        self.assertTrue(ok)
        client = Client(enforce_csrf_checks=True)

        routes = [
            ("/login", "/login", {"email": "adil@kbtu.kz", "password": "1234"}),
            ("/register", "/register", {"name": "Csrf User", "email": "csrf@kbtu.kz", "password": "Password1"}),
            ("/forgot-password", "/forgot-password", {"email": "adil@kbtu.kz"}),
            (f"/reset-password/{reset_token}", f"/reset-password/{reset_token}", {"password": "NewPass12"}),
        ]
        for get_url, post_url, payload in routes:
            with self.subTest(post_url=post_url):
                # 1) Missing token -> 403
                r_missing = client.post(post_url, payload)
                self.assertEqual(r_missing.status_code, 403)
                # 2) Forged token -> 403
                r_invalid = client.post(post_url, {**payload, "csrfmiddlewaretoken": "forged-token-value"})
                self.assertEqual(r_invalid.status_code, 403)
                # 3) Valid token -> succeeds (200 or 302, never 403)
                form_page = client.get(get_url)
                valid_csrf = self._extract_csrf(self.text(form_page))
                self.assertIsNotNone(valid_csrf)
                r_valid = client.post(post_url, {**payload, "csrfmiddlewaretoken": valid_csrf})
                self.assertIn(r_valid.status_code, (200, 302))
                client.logout()

    def test_strict_csrf_enforced_on_all_member_and_admin_post_routes(self):
        """Every authenticated member and admin POST route rejects missing/forged CSRF with 403 and accepts valid CSRF."""
        # Member POST routes: /topup, /book, /cancel
        member_client = Client(enforce_csrf_checks=True)
        self._csrf_login(member_client, "adil@kbtu.kz")
        home_csrf = self._extract_csrf(self.text(member_client.get("/")))
        self.assertIsNotNone(home_csrf)

        # /topup
        self.assertEqual(member_client.post("/topup", {"amount": "15"}).status_code, 403)
        self.assertEqual(
            member_client.post("/topup", {"amount": "15", "csrfmiddlewaretoken": "invalid"}).status_code, 403
        )
        self.assertEqual(
            member_client.post("/topup", {"amount": "15", "csrfmiddlewaretoken": home_csrf}).status_code, 302
        )

        # /book
        self.assertEqual(member_client.post("/book", {"session_id": str(self.open_session.pk)}).status_code, 403)
        self.assertEqual(
            member_client.post(
                "/book", {"session_id": str(self.open_session.pk), "csrfmiddlewaretoken": "invalid"}
            ).status_code,
            403,
        )
        self.assertEqual(
            member_client.post(
                "/book", {"session_id": str(self.open_session.pk), "csrfmiddlewaretoken": home_csrf}
            ).status_code,
            302,
        )

        # /cancel
        booking = self.booking_of(self.adil, self.open_session)
        self.assertEqual(member_client.post("/cancel", {"booking_id": str(booking.pk)}).status_code, 403)
        self.assertEqual(
            member_client.post(
                "/cancel", {"booking_id": str(booking.pk), "csrfmiddlewaretoken": "invalid"}
            ).status_code,
            403,
        )
        self.assertEqual(
            member_client.post(
                "/cancel", {"booking_id": str(booking.pk), "csrfmiddlewaretoken": home_csrf}
            ).status_code,
            302,
        )

        # Admin POST routes: /admin/session/{create,update,delete}, /admin/member/{toggle-status,toggle-role,unlock}
        for _ in range(5):
            svc.authenticate_with_status("zhanibek@kbtu.kz", "wrong")

        admin_client = Client(enforce_csrf_checks=True)
        self._csrf_login(admin_client, "aldair@kbtu.kz")
        admin_csrf = self._extract_csrf(self.text(admin_client.get("/admin")))
        self.assertIsNotNone(admin_csrf)

        temp_sess = TrainingSession.objects.create(
            title="CSRF Target", trainer="Coach", session_date=self.open_session.session_date,
            start_time=self.open_session.start_time, capacity=5,
        )
        admin_routes = [
            ("/admin/session/create", {
                "title": "CSRF Created", "trainer": "Coach", "session_date": self.future_date,
                "start_time": "14:00", "capacity": "6", "price": "12.00",
            }),
            ("/admin/session/update", {
                "session_id": str(temp_sess.pk), "title": "CSRF Updated", "trainer": "Coach",
                "session_date": self.future_date, "start_time": "14:30", "capacity": "8", "price": "15.00",
            }),
            ("/admin/member/toggle-status", {"member_id": str(self.adil.pk)}),
            ("/admin/member/toggle-role", {"member_id": str(self.adil.pk)}),
            ("/admin/member/unlock", {"member_id": str(self.zhanibek.pk)}),
            ("/admin/session/delete", {"session_id": str(temp_sess.pk)}),
        ]
        for post_url, payload in admin_routes:
            with self.subTest(post_url=post_url):
                self.assertEqual(admin_client.post(post_url, payload).status_code, 403)
                self.assertEqual(
                    admin_client.post(post_url, {**payload, "csrfmiddlewaretoken": "bad-token"}).status_code, 403
                )
                ok_resp = admin_client.post(post_url, {**payload, "csrfmiddlewaretoken": admin_csrf})
                self.assertEqual(ok_resp.status_code, 302)

    # ---------------- 2. XSS Escaping ----------------
    def test_xss_payloads_in_session_and_member_names_are_escaped(self):
        xss_title = "<script>alert(1)</script>"
        xss_trainer = "<svg onload=alert(2)>"
        xss_member_name = "<img src=x onerror=alert(1)>"

        ok, _ = svc.admin_create_session(
            self.aldair, xss_title, xss_trainer, self.future_date, "11:00", "5", "10.00"
        )
        self.assertTrue(ok)
        xss_sess = TrainingSession.objects.get(title=xss_title)

        ok, _ = svc.register_member(xss_member_name, "xss@kbtu.kz", "SafePass1")
        self.assertTrue(ok)
        xss_member = Member.objects.get(email="xss@kbtu.kz")
        svc.book_session(xss_member.pk, xss_sess.pk)

        # Check member home page (/) and search query reflection
        self.login("xss@kbtu.kz", "SafePass1")
        home_html = self.text(self.client.get("/", {"q": "<script>alert(9)</script>", "upcoming": "1"}))
        self.assertNotIn("<script>alert(1)</script>", home_html)
        self.assertNotIn("<script>alert(9)</script>", home_html)
        self.assertNotIn("<img src=x onerror=alert(1)>", home_html)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;", home_html)
        self.assertIn("&lt;script&gt;alert(9)&lt;/script&gt;", home_html)

        home_all = self.text(self.client.get("/"))
        self.assertNotIn("<script>alert(1)</script>", home_all)
        self.assertNotIn("<svg onload=alert(2)>", home_all)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", home_all)
        self.assertIn("&lt;svg onload=alert(2)&gt;", home_all)

        # Check /admin, /admin/audit, and /stats
        self.client.logout()
        self.login("aldair@kbtu.kz")
        for url in ("/admin", "/admin/audit", "/stats"):
            with self.subTest(url=url):
                html = self.text(self.client.get(url))
                self.assertNotIn("<script>alert(1)</script>", html)
                self.assertNotIn("<svg onload=alert(2)>", html)
                self.assertNotIn("<img src=x onerror=alert(1)>", html)

    # ---------------- 3. RBAC & Content Headers on CSV Exports ----------------
    def test_csv_exports_enforced_rbac_and_headers(self):
        export_urls = [
            ("/admin/export/payments.csv", "payments.csv"),
            ("/admin/export/bookings.csv", "bookings.csv"),
            ("/admin/export/audit.csv", "audit.csv"),
        ]
        # 1) Unauthenticated -> 302 to /login
        for url, _ in export_urls:
            with self.subTest(role="anon", url=url):
                resp = self.client.get(url)
                self.assertEqual(resp.status_code, 302)
                self.assertIn("/login", resp["Location"])

        # 2) Regular member -> redirected to / with Access denied
        self.login("adil@kbtu.kz")
        for url, _ in export_urls:
            with self.subTest(role="member", url=url):
                resp = self.client.get(url)
                self.assertEqual(resp.status_code, 302)
                self.assertEqual(resp["Location"], "/")
                followed = self.client.get(url, follow=True)
                self.assertIn("Access denied", self.text(followed))

        # 3) Admin -> 200 text/csv attachment, and POST -> 405 Method Not Allowed
        self.client.logout()
        self.login("aldair@kbtu.kz")
        admin_html = self.text(self.client.get("/admin"))
        for url, filename in export_urls:
            self.assertIn(url, admin_html)
            with self.subTest(role="admin", url=url):
                resp = self.client.get(url)
                self.assertEqual(resp.status_code, 200)
                self.assertEqual(resp["Content-Type"], "text/csv; charset=utf-8")
                self.assertEqual(resp["Content-Disposition"], f'attachment; filename="{filename}"')
                post_resp = self.client.post(url)
                self.assertEqual(post_resp.status_code, 405)

    # ---------------- 4. CSV Formula Injection Neutralization ----------------
    def test_csv_formula_injection_neutralized_in_helper_and_exports(self):
        # Unit test _csv_safe across all dangerous leading chars
        for dangerous in ("=SUM(A1:A2)", "+cmd|' /C calc'!A0", "-2+3", "@SUM(1,2)", "\t=evil", "\r=evil"):
            safe = _csv_safe(dangerous)
            self.assertTrue(safe.startswith("'"), f"{dangerous!r} was not prefixed: {safe!r}")
            self.assertEqual(safe, f"'{dangerous}")
        self.assertEqual(_csv_safe(None), "")
        self.assertEqual(_csv_safe("Morning Yoga"), "Morning Yoga")
        self.assertEqual(_csv_safe(42), "42")

        # End-to-end test in all 3 CSV endpoints
        ok, _ = svc.register_member("+cmd_user", "formula@kbtu.kz", "Formula12")
        self.assertTrue(ok)
        evil_member = Member.objects.get(email="formula@kbtu.kz")
        ok, _ = svc.admin_create_session(
            self.aldair, "=SUM(A1:A2)", "@TrainerFormula", self.future_date, "16:00", "5", "12.50"
        )
        self.assertTrue(ok)
        evil_sess = TrainingSession.objects.get(title="=SUM(A1:A2)")
        svc.book_session(evil_member.pk, evil_sess.pk)
        log_action(self.aldair, "session.update", "-targetFormula", "\t=tabFormula")

        self.login("aldair@kbtu.kz")

        # Check bookings.csv
        b_rows = list(csv.reader(io.StringIO(self.text(self.client.get("/admin/export/bookings.csv")))))
        self.assertEqual(
            b_rows[0],
            ["booking_id", "member_name", "member_email", "session_title", "session_date", "start_time", "status", "booked_at"],
        )
        self.assertTrue(any("'+cmd_user" in r and "'=SUM(A1:A2)" in r for r in b_rows[1:]))

        # Check payments.csv (including deleted session fallback)
        temp_del = TrainingSession.objects.create(
            title="Temp Deleted", trainer="Coach", session_date=self.open_session.session_date,
            start_time=self.open_session.start_time, capacity=3,
        )
        svc.book_session(self.adil.pk, temp_del.pk)
        del_id = temp_del.pk
        svc.delete_session(del_id)
        p_rows = list(csv.reader(io.StringIO(self.text(self.client.get("/admin/export/payments.csv")))))
        self.assertEqual(
            p_rows[0],
            ["payment_id", "member_name", "member_email", "session_id", "session_title",
             "amount", "refund_amount", "status", "created_at", "refunded_at"],
        )
        self.assertTrue(any("'+cmd_user" in r and "'=SUM(A1:A2)" in r for r in p_rows[1:]))
        self.assertTrue(any(f"Deleted session #{del_id}" in r for r in p_rows[1:]))

        # Check audit.csv
        a_rows = list(csv.reader(io.StringIO(self.text(self.client.get("/admin/export/audit.csv")))))
        self.assertEqual(a_rows[0], ["id", "created_at", "actor_id", "actor_name", "action", "target", "details"])
        self.assertTrue(any("'-targetFormula" in r and "'\t=tabFormula" in r for r in a_rows[1:]))

    # ---------------- 5. Time-Based Cancellation Policy (< 2h vs >= 2h vs Admin) ----------------
    def _make_timed_session(self, delta, title="Timed Session", price="20.00"):
        fixed_now = timezone.localtime(timezone.now()).replace(hour=14, minute=0, second=0, microsecond=0) + timedelta(days=3)
        start = fixed_now + delta
        sess = TrainingSession.objects.create(
            title=title, trainer="Coach", session_date=start.date(),
            start_time=start.time(), capacity=5, price=Decimal(price),
        )
        return fixed_now, sess

    def test_late_cancellation_policy_member_50pct_vs_early_100pct_vs_admin_100pct(self):
        self.assertEqual(LATE_CANCEL_HOURS, 2)
        self.assertEqual(LATE_CANCEL_REFUND_RATE, 0.5)

        # Case A: Member cancels < 2 hours before start (e.g., 1h 30m left) -> 50% partial_refund
        fixed_now, late_sess = self._make_timed_session(timedelta(hours=1, minutes=30), "Late Spin", "25.00")
        with mock.patch("django.utils.timezone.now", return_value=fixed_now):
            self.login("adil@kbtu.kz")
            start_bal = self.balance_of(self.adil)
            self.book(late_sess.pk)
            self.assertEqual(self.balance_of(self.adil), start_bal - Decimal("25.00"))

            # UI badge "< 2h left: 50% refund" shown on /
            home_before = self.text(self.client.get("/"))
            self.assertIn("&lt; 2h left: 50% refund", home_before)

            booking = self.booking_of(self.adil, late_sess)
            cancel_resp = self.cancel(booking.pk)
            cancel_html = self.text(cancel_resp)
            self.assertIn("$12.50 refunded", cancel_html)
            self.assertIn("50% late-cancellation refund", cancel_html)
            self.assertIn("(50% late cancel)", cancel_html)
            self.assertIn("partial_refund", cancel_html)

            self.assertEqual(self.balance_of(self.adil), start_bal - Decimal("12.50"))
            pay = Payment.objects.get(member=self.adil, session_id=late_sess.pk)
            self.assertEqual(pay.status, PaymentStatus.PARTIAL_REFUND)
            self.assertEqual(pay.refund_amount, Decimal("12.50"))
            self.client.logout()

        # Case B: Member cancels >= 2 hours before start (exact 2h boundary) -> 100% refunded
        fixed_now2, early_sess = self._make_timed_session(timedelta(hours=2), "Boundary Pilates", "20.00")
        with mock.patch("django.utils.timezone.now", return_value=fixed_now2):
            self.login("adil@kbtu.kz")
            bal_before = self.balance_of(self.adil)
            self.book(early_sess.pk)
            home_early = self.text(self.client.get("/"))
            self.assertNotIn("&lt; 2h left: 50% refund", home_early)

            booking2 = self.booking_of(self.adil, early_sess)
            resp2 = self.cancel(booking2.pk)
            self.assertIn("$20.00 refunded", self.text(resp2))
            self.assertNotIn("late-cancellation", self.text(resp2))
            self.assertEqual(self.balance_of(self.adil), bal_before)
            pay2 = Payment.objects.get(member=self.adil, session_id=early_sess.pk)
            self.assertEqual(pay2.status, PaymentStatus.REFUNDED)
            self.assertEqual(pay2.refund_amount, Decimal("20.00"))
            self.client.logout()

        # Case C: Admin cancels member's booking < 2 hours before start (45m left) -> 100% refunded
        fixed_now3, admin_sess = self._make_timed_session(timedelta(minutes=45), "Admin Rescheduled HIIT", "30.00")
        with mock.patch("django.utils.timezone.now", return_value=fixed_now3):
            svc.book_session(self.zhanibek.pk, admin_sess.pk)
            z_bal_after_book = self.balance_of(self.zhanibek)
            booking3 = self.booking_of(self.zhanibek, admin_sess)

            self.login("aldair@kbtu.kz")
            resp3 = self.cancel(booking3.pk, next="admin")
            self.assertIn("$30.00 refunded", self.text(resp3))
            self.assertNotIn("late-cancellation", self.text(resp3))
            self.assertEqual(self.balance_of(self.zhanibek), z_bal_after_book + Decimal("30.00"))
            pay3 = Payment.objects.get(member=self.zhanibek, session_id=admin_sess.pk)
            self.assertEqual(pay3.status, PaymentStatus.REFUNDED)
            self.assertEqual(pay3.refund_amount, Decimal("30.00"))

        # Verify payment overview accounting invariant: net_revenue + total_refunded == gross_volume
        summary, _ = svc.get_payment_overview()
        self.assertEqual(summary["net_revenue"] + summary["total_refunded"], summary["gross_volume"])

    # ---------------- 6. Boundary Value Analysis & Negative Inputs ----------------
    def test_boundary_values_for_sessions_topup_and_non_integer_ids(self):
        # Invalid calendar date (2026-02-30) & invalid time (25:99) & capacity/price upper bounds
        bad_sessions = [
            (("Valid", "Coach", "2026-02-30", "10:00", "10", "10"), "YYYY-MM-DD"),
            (("Valid", "Coach", self.future_date, "25:99", "10", "10"), "HH:MM"),
            (("Valid", "Coach", self.future_date, "10:00", "-1", "10"), "greater than 0"),
            (("Valid", "Coach", self.future_date, "10:00", "0", "10"), "greater than 0"),
            (("Valid", "Coach", self.future_date, "10:00", "100001", "10"), "too large"),
            (("Valid", "Coach", self.future_date, "10:00", "10", "-0.01"), "0 or greater"),
            (("Valid", "Coach", self.future_date, "10:00", "10", "100000.01"), "too large"),
        ]
        for args, expected in bad_sessions:
            with self.subTest(args=args):
                ok, msg = svc.create_session(*args)
                self.assertFalse(ok)
                self.assertIn(expected, msg)

        # Free session ($0.00) and minimum capacity (1) boundary succeed
        ok, _ = svc.create_session("Free Intro", "Coach", self.future_date, "08:00", "1", "0")
        self.assertTrue(ok)

        # Top-up boundaries: min positive ($0.01), max ($10,000), unknown member, balance cap ($9,999,999)
        self.assertTrue(svc.topup_balance(self.adil.pk, "0.01")[0])
        self.assertEqual(svc.topup_balance(999999, "10")[1], "Member not found.")
        Member.objects.filter(pk=self.adil.pk).update(balance=Decimal("9995000.00"))
        ok, msg = svc.topup_balance(self.adil.pk, "6000")
        self.assertFalse(ok)
        self.assertIn("Balance limit reached", msg)

        # Non-integer / malformed IDs on HTTP POST endpoints do not crash (500)
        self.login("aldair@kbtu.kz")
        non_int_routes = [
            ("/book", {"session_id": "not-an-int"}),
            ("/cancel", {"booking_id": "abc"}),
            ("/admin/session/update", {"session_id": "xyz", "title": "T", "trainer": "C",
                                       "session_date": self.future_date, "start_time": "10:00", "capacity": "5"}),
            ("/admin/session/delete", {"session_id": "xyz"}),
            ("/admin/member/toggle-status", {"member_id": "xyz"}),
            ("/admin/member/toggle-role", {"member_id": "xyz"}),
            ("/admin/member/unlock", {"member_id": "xyz"}),
        ]
        for url, data in non_int_routes:
            with self.subTest(url=url):
                resp = self.client.post(url, data, follow=True)
                self.assertEqual(resp.status_code, 200)

        # Double-cancellation idempotency: second cancel fails cleanly without double refund
        svc.book_session(self.iskander.pk, self.open_session.pk)
        b_id = self.booking_of(self.iskander, self.open_session).pk
        self.assertTrue(svc.cancel_booking(self.iskander.pk, b_id)[0])
        bal_after_first = self.balance_of(self.iskander)
        ok2, msg2 = svc.cancel_booking(self.iskander.pk, b_id)
        self.assertFalse(ok2)
        self.assertEqual(msg2, "Booking not found.")
        self.assertEqual(self.balance_of(self.iskander), bal_after_first)

    # ---------------- 7. Database Constraints & Edge-Case Coverage ----------------
    def test_payment_check_constraints_and_edge_branches(self):
        # Payment status CHECK allows partial_refund, blocks unknown status and negative refund_amount
        p = Payment.objects.create(
            member=self.adil, session_id=self.open_session.pk,
            amount=Decimal("20.00"), refund_amount=Decimal("10.00"), status=PaymentStatus.PARTIAL_REFUND,
        )
        self.assertIn("20.00", str(p))
        with self.assertRaises(IntegrityError), transaction.atomic():
            Payment.objects.create(
                member=self.adil, session_id=self.open_session.pk,
                amount=Decimal("10.00"), refund_amount=Decimal("-1.00"), status=PaymentStatus.REFUNDED,
            )
        with self.assertRaises(IntegrityError), transaction.atomic():
            Payment.objects.filter(pk=p.pk).update(status="voided")

        # authenticate() convenience wrapper & password reset / missing entity negative branches
        self.assertEqual(svc.authenticate("adil@kbtu.kz", "1234"), self.adil)
        self.assertIsNone(svc.authenticate("nobody@kbtu.kz", "1234"))
        self.assertFalse(svc.create_password_reset("")[0])
        self.assertFalse(svc.create_password_reset("unknown@kbtu.kz")[0])
        self.assertIsNotNone(svc.validate_reset_token("")[1])
        self.assertIsNotNone(svc.validate_reset_token("missing-token")[1])
        self.assertFalse(svc.reset_password_with_token("missing-token", "ValidPass1")[0])
        self.assertEqual(svc.toggle_member_status(999999)[1], "Member not found.")
        self.assertEqual(svc.book_session(999999, self.open_session.pk)[1], "Member or session not found.")

        # Load levels (Medium 60-89%, High 90-99%, Full 100%)
        self.assertEqual(svc._load_meta(7, 10)[2], "Medium")
        self.assertEqual(svc._load_meta(9, 10)[2], "High")
        self.assertEqual(svc._load_meta(10, 10)[2], "Full")

        # Admin update price formatting in audit log
        ok, _ = svc.admin_update_session(
            self.aldair, self.boxing.pk, "Boxing", "Daniyar", self.future_date, "18:00", "3", "25.00"
        )
        self.assertTrue(ok)
        self.assertIn("20.00 -> 25.00", AuditLog.objects.filter(action="session.update").first().details)

        # Model __str__, superuser creation, AuditLogAdmin read-only guards, WSGI/ASGI entrypoints
        su = Member.objects.create_superuser("root@kbtu.kz", name="Root", password="RootPass1")
        self.assertTrue(su.is_staff)
        self.assertTrue(su.has_perm("gym.view_payment"))
        self.assertTrue(su.has_module_perms("gym"))
        self.assertIn("root@kbtu.kz", str(su))
        with self.assertRaises(ValueError):
            Member.objects.create_user("", name="NoEmail", password="Password1")

        _, tok, _ = svc.create_password_reset("adil@kbtu.kz")
        pr = PasswordReset.objects.get(token=tok)
        self.assertIn("used=False", str(pr))
        self.assertIn("Testing Session", str(self.open_session))
        b = Booking.objects.create(member=self.zhanibek, session=self.open_session)
        self.assertIn("confirmed", str(b))
        entry = log_action(self.aldair, "session.create", "X", "Y")
        self.assertIn("session.create", str(entry))

        ro_admin = AuditLogAdmin(AuditLog, AdminSite())
        self.assertFalse(ro_admin.has_add_permission(None))
        self.assertFalse(ro_admin.has_change_permission(None))
        self.assertFalse(ro_admin.has_delete_permission(None))

        # /tests timeout handling & seed_db admin fallback + seed_demo --reset on temp DB
        self.login("aldair@kbtu.kz")
        with mock.patch("gym.views.subprocess.run", side_effect=subprocess.TimeoutExpired(cmd="test", timeout=240)):
            timeout_html = self.text(self.client.get("/tests"))
            self.assertIn("Timed out", timeout_html)

        Member.objects.filter(role=Role.ADMIN).update(role=Role.MEMBER)
        self.assertFalse(seed_db(extended=False))
        self.assertTrue(Member.objects.filter(role=Role.ADMIN).exists())

        import config.asgi  # noqa: F401
        import config.wsgi  # noqa: F401


class ConcurrencySafetyTests(TransactionTestCase):
    """Multithreaded tests proving BEGIN IMMEDIATE prevents TOCTOU overbooking and double-refunds."""

    def test_concurrent_booking_last_spot_and_concurrent_cancellation(self):
        fd, tmp_db = tempfile.mkstemp(suffix=".sqlite3")
        os.close(fd)
        orig_name = connections.databases["default"]["NAME"]
        keeper = sqlite3.connect(orig_name, uri=True) if "mode=memory" in str(orig_name) else None
        try:
            connections["default"].close()
            connections.databases["default"]["NAME"] = tmp_db
            connections["default"].settings_dict["NAME"] = tmp_db
            call_command("seed_demo", "--core", "--reset", stdout=io.StringIO())
            self.assertEqual(Member.objects.count(), 5)

            contenders = list(Member.objects.filter(membership_status="active").order_by("id")[:4])
            one_spot = TrainingSession.objects.create(
                title="One Spot Sprint", trainer="Coach",
                session_date=timezone.localdate() + timedelta(days=5),
                start_time=time(12, 0), capacity=1, price=Decimal("15.00"),
            )
            connections["default"].close()

            # 1) 4 threads race for capacity=1 -> all 4 complete cleanly, 1 succeeds, 3 get "full"
            barrier = threading.Barrier(len(contenders))
            results, errors = [], []
            lock = threading.Lock()

            def worker_book(mid):
                try:
                    barrier.wait(timeout=5)
                    res = svc.book_session(mid, one_spot.pk)
                    with lock:
                        results.append(res)
                except Exception as exc:  # pragma: no cover
                    with lock:
                        errors.append(exc)
                finally:
                    connections.close_all()

            threads = [threading.Thread(target=worker_book, args=(m.pk,)) for m in contenders]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=10)

            self.assertEqual(errors, [])
            self.assertEqual(len(results), 4)
            self.assertEqual(sum(1 for ok, _ in results if ok), 1)
            self.assertEqual(sum(1 for ok, msg in results if not ok and "full" in msg), 3)
            self.assertEqual(Booking.objects.filter(session=one_spot).count(), 1)
            self.assertEqual(Payment.objects.filter(session_id=one_spot.pk, status="paid").count(), 1)

            # 2) 4 threads race to cancel that single booking -> 1 refund, 3 "Booking not found."
            winner_booking = Booking.objects.get(session=one_spot)
            winner_id = winner_booking.member_id
            bal_before_cancel = Member.objects.get(pk=winner_id).balance
            connections["default"].close()

            barrier2 = threading.Barrier(4)
            cancel_results, cancel_errors = [], []

            def worker_cancel():
                try:
                    barrier2.wait(timeout=5)
                    res = svc.cancel_booking(winner_id, winner_booking.pk)
                    with lock:
                        cancel_results.append(res)
                except Exception as exc:  # pragma: no cover
                    with lock:
                        cancel_errors.append(exc)
                finally:
                    connections.close_all()

            c_threads = [threading.Thread(target=worker_cancel) for _ in range(4)]
            for t in c_threads:
                t.start()
            for t in c_threads:
                t.join(timeout=10)

            self.assertEqual(cancel_errors, [])
            self.assertEqual(len(cancel_results), 4)
            self.assertEqual(sum(1 for ok, _ in cancel_results if ok), 1)
            self.assertEqual(sum(1 for ok, msg in cancel_results if not ok and "not found" in msg), 3)
            self.assertEqual(Member.objects.get(pk=winner_id).balance, bal_before_cancel + Decimal("15.00"))
        finally:
            connections.close_all()
            connections.databases["default"]["NAME"] = orig_name
            connections["default"].settings_dict["NAME"] = orig_name
            connections["default"].ensure_connection()
            if keeper is not None:
                keeper.close()
            if os.path.exists(tmp_db):
                os.remove(tmp_db)

