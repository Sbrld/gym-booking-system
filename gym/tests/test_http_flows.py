"""The 31 tests of the Flask project (test_app.py), ported to Django TestCase.

Run:  python manage.py test gym.tests.test_http_flows -v 2

Each test runs in its own transaction on a temporary in-memory database; gym.db is not touched.
Tests 01-10: booking, login, access control.
Tests 11-20: cancellation, registration, admin training management.
Tests 21-31: payments, refunds, RBAC, lockout, password reset, CSRF, occupancy.
Differences to the Flask version: CSRF failure is HTTP 403 (Django) instead of 400, and the
occupancy chart is a <script> data block instead of an <svg>.
"""
import re
from decimal import Decimal

from django.test import Client

from accounts.models import Member
from gym.models import Booking, Payment, TrainingSession
from .base import GymTestCase


class GymBookingTests(GymTestCase):
    # ---------------- 01-10: booking, login, access control ----------------
    def test_01_valid_booking_creates_one_record(self):
        self.login()
        response = self.book(self.open_session.pk)
        self.assertIn("Booked: Testing Session", self.text(response))
        self.assertEqual(self.count_bookings(self.adil, self.open_session), 1)

    def test_02_duplicate_booking_rejected(self):
        self.login()
        self.book(self.open_session.pk)
        response = self.book(self.open_session.pk)
        self.assertIn("already registered", self.text(response))
        self.assertEqual(self.count_bookings(self.adil, self.open_session), 1)

    def test_03_full_session_rejected(self):
        self.login()
        response = self.book(self.yoga.pk)  # seeded Yoga: capacity 2, already 2 booked
        self.assertIn("session is full", self.text(response))
        self.assertEqual(self.count_bookings(self.adil, self.yoga), 0)

    def test_04_expired_membership_rejected(self):
        self.login("expired@kbtu.kz")
        response = self.book(self.open_session.pk)
        self.assertIn("membership has expired", self.text(response))
        self.assertEqual(self.count_bookings(self.expired, self.open_session), 0)

    def test_05_past_session_rejected(self):
        self.login()
        response = self.book(self.past_yoga.pk)
        self.assertIn("already started or finished", self.text(response))
        self.assertEqual(self.count_bookings(self.adil, self.past_yoga), 0)

    def test_06_wrong_password_rejected(self):
        response = self.login(password="incorrect")
        self.assertIn("Wrong email or password", self.text(response))
        self.assertFalse(self.is_logged_in())

    def test_07_member_cannot_access_admin(self):
        self.login()
        response = self.client.get("/admin", follow=True)
        self.assertIn("Access denied", self.text(response))
        self.assertNotIn("All bookings", self.text(response))

    def test_08_anonymous_booking_requires_login(self):
        response = self.client.post("/book", {"session_id": self.open_session.pk})
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response["Location"])
        self.assertEqual(self.count_bookings(self.adil, self.open_session), 0)

    def test_09_admin_can_access_admin_page(self):
        self.login("aldair@kbtu.kz")
        response = self.client.get("/admin")
        self.assertEqual(response.status_code, 200)
        self.assertIn("All bookings", self.text(response))

    def test_10_booking_uses_logged_in_identity(self):
        # Adil is logged in but tries to book as Iskander.
        self.login()
        self.client.post("/book", {"session_id": self.open_session.pk, "member_id": str(self.iskander.pk)})
        self.assertEqual(self.count_bookings(self.adil, self.open_session), 1)
        self.assertEqual(self.count_bookings(self.iskander, self.open_session), 0)

    # ---------------- 11-15: cancellation ----------------
    def test_11_member_can_cancel_own_booking(self):
        self.login()
        self.book(self.open_session.pk)
        booking = self.booking_of(self.adil, self.open_session)
        response = self.cancel(booking.pk)
        self.assertIn("Cancelled: Testing Session", self.text(response))
        self.assertEqual(self.count_bookings(self.adil, self.open_session), 0)

    def test_12_member_cannot_cancel_someone_elses_booking(self):
        self.login()  # Adil; Aldair is registered for the seeded Yoga
        booking = self.booking_of(self.aldair, self.yoga)
        response = self.cancel(booking.pk)
        self.assertIn("only cancel your own bookings", self.text(response))
        self.assertEqual(self.count_bookings(self.aldair, self.yoga), 1)

    def test_13_cancel_past_session_rejected(self):
        booking = Booking.objects.create(member=self.adil, session=self.past_yoga)  # bypasses business rules
        self.login()
        response = self.cancel(booking.pk)
        self.assertIn("already started or finished", self.text(response))
        self.assertEqual(self.count_bookings(self.adil, self.past_yoga), 1)

    def test_14_admin_can_cancel_any_booking(self):
        self.login("aldair@kbtu.kz")
        booking = self.booking_of(self.iskander, self.yoga)
        response = self.cancel(booking.pk, next="admin")
        self.assertIn("Cancelled: Yoga", self.text(response))
        self.assertEqual(self.count_bookings(self.iskander, self.yoga), 0)

    def test_15_can_rebook_after_cancellation(self):
        self.login()
        self.book(self.open_session.pk)
        self.cancel(self.booking_of(self.adil, self.open_session).pk)
        self.assertEqual(self.count_bookings(self.adil, self.open_session), 0)
        response = self.book(self.open_session.pk)
        self.assertIn("Booked: Testing Session", self.text(response))
        self.assertEqual(self.count_bookings(self.adil, self.open_session), 1)

    # ---------------- 16-18: registration ----------------
    def test_16_registration_creates_active_member_who_can_log_in(self):
        response = self.register("New User", "new.user@kbtu.kz", "secret12")
        self.assertIn("Account created", self.text(response))
        m = Member.objects.get(email="new.user@kbtu.kz")
        self.assertEqual((m.membership_status, m.role), ("active", "member"))
        self.login("new.user@kbtu.kz", "secret12")
        self.assertTrue(self.is_logged_in())
        self.assertEqual(int(self.client.session["_auth_user_id"]), m.pk)

    def test_17_registration_with_existing_email_rejected(self):
        response = self.register("Fake Adil", "ADIL@KBTU.KZ", "secret12")  # same address, upper case
        self.assertIn("already exists", self.text(response))
        self.assertEqual(Member.objects.filter(email="adil@kbtu.kz").count(), 1)

    def test_18_registration_with_invalid_data_rejected(self):
        cases = [
            ("Bad Email", "not-an-email", "secret12", "valid email"),
            ("Short Pw", "short.pw@kbtu.kz", "abc123", "at least 8 characters"),
            ("No Digit", "no.digit@kbtu.kz", "onlyletters", "at least one digit"),
            ("No Letter", "no.letter@kbtu.kz", "12345678", "at least one letter"),
            ("", "no.name@kbtu.kz", "secret12", "Name is required"),
        ]
        for name, email, password, expected in cases:
            with self.subTest(name=name or "<empty>", email=email):
                response = self.register(name, email, password)
                self.assertIn(expected, self.text(response))
                self.assertEqual(Member.objects.filter(email=email).count(), 0)

    # ---------------- 19-20: admin manages trainings ----------------
    def test_19_admin_can_create_training(self):
        self.login("aldair@kbtu.kz")
        response = self.client.post("/admin/session/create", {
            "title": "Pilates", "trainer": "Aigul", "session_date": self.future_date,
            "start_time": "15:30", "capacity": "8"}, follow=True)
        self.assertIn("Training created: Pilates", self.text(response))
        self.assertEqual(TrainingSession.objects.filter(title="Pilates").count(), 1)

    def test_20_capacity_cannot_be_lower_than_confirmed_bookings(self):
        self.login("aldair@kbtu.kz")
        response = self.client.post("/admin/session/update", {
            "session_id": str(self.yoga.pk), "title": "Yoga", "trainer": "Aigerim",
            "session_date": self.future_date, "start_time": "10:00", "capacity": "1"}, follow=True)
        self.assertIn("Capacity cannot be lower than the 2 bookings", self.text(response))
        self.yoga.refresh_from_db()
        self.assertEqual(self.yoga.capacity, 2)  # unchanged

    # ---------------- 21-31: payments, refunds, RBAC, security, occupancy ----------------
    def test_21_topup_increases_balance_and_shows_in_ui(self):
        self.login()
        before = self.balance_of(self.adil)
        response = self.client.post("/topup", {"amount": "45.50"}, follow=True)
        self.assertIn("Balance topped up by $45.50", self.text(response))
        self.assertEqual(self.balance_of(self.adil), before + Decimal("45.50"))

    def test_22_booking_deducts_balance_and_cancel_refunds_with_history(self):
        self.login()
        before = self.balance_of(self.adil)
        book_resp = self.book(self.open_session.pk)  # default price $10.00
        self.assertIn("$10.00 paid", self.text(book_resp))
        self.assertEqual(self.balance_of(self.adil), before - Decimal("10.00"))
        cancel_resp = self.cancel(self.booking_of(self.adil, self.open_session).pk)
        self.assertIn("$10.00 refunded", self.text(cancel_resp))
        self.assertIn("refunded", self.text(cancel_resp))
        self.assertEqual(self.balance_of(self.adil), before)
        self.assertEqual(Payment.objects.filter(member=self.adil, status="refunded").count(), 1)

    def test_23_insufficient_balance_blocks_booking_via_http(self):
        Member.objects.filter(pk=self.adil.pk).update(balance=Decimal("2.00"))
        self.login()
        response = self.book(self.open_session.pk)
        self.assertIn("Insufficient balance", self.text(response))
        self.assertEqual(self.count_bookings(self.adil, self.open_session), 0)
        self.assertEqual(self.balance_of(self.adil), Decimal("2.00"))

    def test_24_admin_member_management_toggle_status_and_role(self):
        self.login("aldair@kbtu.kz")
        resp = self.client.post("/admin/member/toggle-status", {"member_id": str(self.adil.pk)}, follow=True)
        self.assertIn("expired", self.text(resp))
        resp2 = self.client.post("/admin/member/toggle-role", {"member_id": str(self.aldair.pk)}, follow=True)
        self.assertIn("last admin", self.text(resp2))  # cannot demote the last admin
        self.client.post("/admin/member/toggle-role", {"member_id": str(self.adil.pk)}, follow=True)
        self.adil.refresh_from_db()
        self.assertEqual(self.adil.role, "admin")

    def test_25_stale_session_role_rejected_after_db_demotion(self):
        self.login("aldair@kbtu.kz")
        Member.objects.filter(pk=self.aldair.pk).update(role="member")  # demoted behind the session's back
        resp = self.client.get("/admin", follow=True)
        self.assertIn("Access denied", self.text(resp))
        cancel_resp = self.cancel(self.booking_of(self.iskander, self.yoga).pk, next="admin")
        self.assertIn("only cancel your own bookings", self.text(cancel_resp))
        self.assertEqual(self.count_bookings(self.iskander, self.yoga), 1)

    def test_26_deleted_user_session_cleared_and_redirected(self):
        self.login()
        Member.objects.filter(pk=self.adil.pk).delete()
        resp = self.client.get("/tests")
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/login", resp["Location"])
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 302)

    def test_27_login_lockout_after_five_failures_via_http(self):
        for _ in range(4):
            self.assertIn("Wrong email or password", self.text(self.login(password="bad")))
        self.assertIn("locked", self.text(self.login(password="bad")).lower())
        self.assertIn("locked", self.text(self.login(password="1234")).lower())  # correct password blocked too
        self.assertFalse(self.is_logged_in())

    def test_28_forgot_and_reset_password_end_to_end(self):
        resp = self.client.post("/forgot-password", {"email": "adil@kbtu.kz"}, follow=True)
        self.assertEqual(resp.status_code, 200)
        match = re.search(r"/reset-password/([A-Za-z0-9_-]+)", self.text(resp))
        self.assertIsNotNone(match, "Reset link was not displayed on forgot-password page")
        token = match.group(1)
        reset_resp = self.client.post(f"/reset-password/{token}", {"password": "newsecret1"}, follow=True)
        self.assertIn("Password updated successfully", self.text(reset_resp))
        self.assertIn("Wrong email or password", self.text(self.login(password="1234")))
        self.assertEqual(self.login(password="newsecret1").status_code, 302)
        reuse_resp = self.client.get(f"/reset-password/{token}")
        self.assertIn("already been used", self.text(reuse_resp))

    def test_29_csrf_blocks_missing_token_and_allows_valid_token(self):
        client = Client(enforce_csrf_checks=True)
        bad = client.post("/login", {"email": "adil@kbtu.kz", "password": "1234"})
        self.assertEqual(bad.status_code, 403)  # Django answers 403 (Flask answered 400)
        page = client.get("/login")
        match = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', self.text(page))
        self.assertIsNotNone(match)
        good = client.post("/login", {"csrfmiddlewaretoken": match.group(1),
                                      "email": "adil@kbtu.kz", "password": "1234"})
        self.assertEqual(good.status_code, 302)

    def test_30_occupancy_dashboard_renders_on_home_and_admin(self):
        self.login("aldair@kbtu.kz")
        home = self.text(self.client.get("/"))
        self.assertIn("Club occupancy", home)
        self.assertIn('id="club-load-data"', home)
        admin_page = self.text(self.client.get("/admin"))
        self.assertIn("Club occupancy", admin_page)
        self.assertIn("Payments &amp; Revenue Overview", admin_page)

    def test_31_regular_member_blocked_from_admin_member_routes(self):
        self.login()  # Adil (regular member)
        r1 = self.client.post("/admin/member/toggle-status", {"member_id": str(self.iskander.pk)}, follow=True)
        r2 = self.client.post("/admin/member/toggle-role", {"member_id": str(self.adil.pk)}, follow=True)
        self.assertIn("Access denied", self.text(r1))
        self.assertIn("Access denied", self.text(r2))
        self.adil.refresh_from_db()
        self.assertEqual(self.adil.role, "member")


class AdminUnlockHttpTests(GymTestCase):
    """Admin unlocks a locked member; password complexity on registration and reset."""

    def lock_adil(self):
        for _ in range(5):
            self.client.post("/login", {"email": "adil@kbtu.kz", "password": "bad"})
        self.client.logout()
        self.adil.refresh_from_db()
        self.assertTrue(self.adil.is_locked)

    def test_32_admin_can_unlock_locked_member(self):
        self.lock_adil()
        self.assertIn("locked", self.text(self.login(password="1234")).lower())
        self.login("aldair@kbtu.kz")
        resp = self.client.post("/admin/member/unlock", {"member_id": str(self.adil.pk)}, follow=True)
        self.assertIn("Account unlocked", self.text(resp))
        self.client.logout()
        self.assertEqual(self.login(password="1234").status_code, 302)  # can log in again
        self.assertTrue(self.is_logged_in())

    def test_33_member_cannot_unlock(self):
        self.lock_adil()
        self.login("iskander@kbtu.kz")
        resp = self.client.post("/admin/member/unlock", {"member_id": str(self.adil.pk)}, follow=True)
        self.assertIn("Access denied", self.text(resp))
        self.adil.refresh_from_db()
        self.assertTrue(self.adil.is_locked)

    def test_34_unlock_is_written_to_audit_log(self):
        from gym.models import AuditLog
        self.lock_adil()
        self.login("aldair@kbtu.kz")
        self.client.post("/admin/member/unlock", {"member_id": str(self.adil.pk)})
        self.assertTrue(AuditLog.objects.filter(action="member.unlock", actor_id=self.aldair.pk).exists())

    def test_35_unlock_of_unlocked_member_is_refused(self):
        self.login("aldair@kbtu.kz")
        resp = self.client.post("/admin/member/unlock", {"member_id": str(self.adil.pk)}, follow=True)
        self.assertIn("is not locked", self.text(resp))

    def test_36_reset_password_must_be_strong(self):
        resp = self.client.post("/forgot-password", {"email": "adil@kbtu.kz"}, follow=True)
        token = re.search(r"/reset-password/([A-Za-z0-9_-]+)", self.text(resp)).group(1)
        weak = self.client.post(f"/reset-password/{token}", {"password": "onlyletters"}, follow=True)
        self.assertIn("at least one digit", self.text(weak))
        self.assertEqual(self.login(password="1234").status_code, 302)  # old password still works
