"""Tests of the service layer, audit log, statistics, club occupancy, the /tests page and the project setup.

Run:  python manage.py test gym.tests.test_services -v 2
(These replace the ~100 tests that ran inside the Flask app on the /tests page: they cover the same
areas - validation, payments, RBAC, audit log, statistics, club occupancy - on the Django code.)
"""
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from io import StringIO
from types import SimpleNamespace
from unittest import mock

from django.core.management import call_command
from django.utils import timezone

from accounts.models import Member
from gym import services as svc
from gym.audit import get_audit_log, get_audit_summary
from gym.models import AuditLog, Booking, Payment, TrainingSession
from gym.seed import seed_db
from .base import GymTestCase


class ValidationTests(GymTestCase):
    def test_topup_validation(self):
        cases = [("abc", "valid number"), ("", "valid number"), ("-5", "greater than 0"), ("0", "greater than 0"),
                 ("nan", "greater than 0"), ("inf", "greater than 0"), ("10001", "cannot exceed")]
        before = self.balance_of(self.adil)
        for amount, expected in cases:
            with self.subTest(amount=amount):
                ok, msg = svc.topup_balance(self.adil.pk, amount)
                self.assertFalse(ok)
                self.assertIn(expected, msg)
        self.assertEqual(self.balance_of(self.adil), before)
        ok, msg = svc.topup_balance(self.adil.pk, "10000")
        self.assertTrue(ok)

    def test_session_field_validation(self):
        base = ("Y", "T", self.future_date, "10:00", "5", "10")
        cases = [
            (("", "T", self.future_date, "10:00", "5", "10"), "required"),
            (("Y", "T", "12.11.2026", "10:00", "5", "10"), "YYYY-MM-DD"),
            (("Y", "T", self.future_date, "10am", "5", "10"), "HH:MM"),
            (("Y", "T", self.future_date, "10:00", "abc", "10"), "whole number"),
            (("Y", "T", self.future_date, "10:00", "0", "10"), "greater than 0"),
            (("Y", "T", self.future_date, "10:00", "5", "abc"), "valid number"),
            (("Y", "T", self.future_date, "10:00", "5", "-1"), "0 or greater"),
            (("Y", "T", self.future_date, "10:00", "5", "nan"), "0 or greater"),
        ]
        for args, expected in cases:
            with self.subTest(args=args):
                ok, msg = svc.create_session(*args)
                self.assertFalse(ok)
                self.assertIn(expected, msg)
        self.assertTrue(svc.create_session(*base)[0])

    def test_update_keeps_old_price_when_price_is_empty(self):
        ok, _ = svc.update_session(self.boxing.pk, "Boxing", "Daniyar", self.future_date, "18:00", "3", "")
        self.assertTrue(ok)
        self.boxing.refresh_from_db()
        self.assertEqual(self.boxing.price, Decimal("20.00"))

    def test_update_and_delete_unknown_session(self):
        self.assertEqual(svc.update_session(99999, "a", "b", self.future_date, "10:00", "5")[1], "Training not found.")
        self.assertEqual(svc.delete_session(99999)[1], "Training not found.")


class PaymentAndRoleTests(GymTestCase):
    def test_booking_is_atomic_when_payment_fails(self):
        before = self.balance_of(self.adil)
        with mock.patch.object(Payment.objects, "create", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                svc.book_session(self.adil.pk, self.open_session.pk)
        self.assertEqual(self.balance_of(self.adil), before)  # money not taken
        self.assertEqual(self.count_bookings(self.adil, self.open_session), 0)

    def test_last_place_cannot_be_booked_twice(self):
        self.assertTrue(svc.book_session(self.adil.pk, self.open_session.pk)[0])
        self.assertTrue(svc.book_session(self.zhanibek.pk, self.open_session.pk)[0])  # capacity 2 reached
        ok, msg = svc.book_session(self.iskander.pk, self.open_session.pk)
        self.assertFalse(ok)
        self.assertIn("full", msg)

    def test_payment_history_survives_deleting_a_training(self):
        svc.book_session(self.adil.pk, self.open_session.pk)
        sid = self.open_session.pk
        ok, msg = svc.delete_session(sid)
        self.assertTrue(ok)
        self.assertFalse(Booking.objects.filter(session_id=sid).exists())
        payments = svc.get_member_payments(self.adil.pk)
        self.assertEqual(payments[0]["title"], f"Deleted session #{sid}")

    def test_payment_overview_numbers(self):
        svc.book_session(self.adil.pk, self.open_session.pk)  # +10 paid
        booking = self.booking_of(self.adil, self.open_session)
        svc.cancel_booking(self.adil.pk, booking.pk)           # 10 refunded
        summary, recent = svc.get_payment_overview()
        # seed: 2 paid payments of 15 (Yoga), plus our 10 now refunded
        self.assertEqual(summary["paid_count"], 2)
        self.assertEqual(summary["refunded_count"], 1)
        self.assertEqual(summary["net_revenue"], Decimal("30.00"))
        self.assertEqual(summary["total_refunded"], Decimal("10.00"))
        self.assertEqual(summary["gross_volume"], Decimal("40.00"))
        self.assertEqual(len(recent), 3)

    def test_role_rules(self):
        self.assertEqual(svc.toggle_member_role(self.aldair.pk, self.aldair.pk)[1],
                         "You cannot demote yourself because you are the last admin.")
        self.assertEqual(svc.toggle_member_role(self.adil.pk, self.aldair.pk)[1], "Cannot demote the last admin.")
        self.assertTrue(svc.toggle_member_role(self.aldair.pk, self.adil.pk)[0])  # Adil -> admin
        self.assertTrue(svc.toggle_member_role(self.aldair.pk, self.aldair.pk)[0])  # now Aldair can be demoted
        self.assertEqual(svc.toggle_member_role(self.aldair.pk, 99999)[1], "Member not found.")

    def test_lockout_is_cleared_by_correct_password_before_limit(self):
        for _ in range(3):
            svc.authenticate_with_status("adil@kbtu.kz", "bad")
        self.adil.refresh_from_db()
        self.assertEqual(self.adil.failed_attempts, 3)
        member, err = svc.authenticate_with_status("ADIL@kbtu.kz ", "1234")  # e-mail is normalised
        self.assertIsNotNone(member)
        self.adil.refresh_from_db()
        self.assertEqual(self.adil.failed_attempts, 0)

    def test_expired_reset_token_rejected(self):
        ok, token, _ = svc.create_password_reset("adil@kbtu.kz")
        self.assertTrue(ok)
        from accounts.models import PasswordReset
        PasswordReset.objects.filter(token=token).update(expires_at=timezone.now() - timedelta(minutes=1))
        self.assertIn("expired", svc.validate_reset_token(token)[1])
        self.assertFalse(svc.reset_password_with_token(token, "newpass1")[0])


class AuditLogTests(GymTestCase):
    def actions(self):
        return list(AuditLog.objects.order_by("id").values_list("action", flat=True))

    def test_admin_actions_are_logged_only_on_success(self):
        svc.admin_create_session(self.aldair, "Pilates", "Aigul", self.future_date, "15:30", "8", "12")
        s = TrainingSession.objects.get(title="Pilates")
        svc.admin_update_session(self.aldair, s.pk, "Pilates", "Aigul", self.future_date, "16:00", "8", "12")
        svc.admin_toggle_status(self.aldair, self.adil.pk)
        svc.admin_toggle_role(self.aldair, self.adil.pk)
        svc.admin_delete_session(self.aldair, s.pk)
        self.assertEqual(self.actions(), ["session.create", "session.update", "member.status",
                                          "member.role", "session.delete"])
        n = AuditLog.objects.count()
        svc.admin_create_session(self.aldair, "", "x", self.future_date, "10:00", "5")      # invalid
        svc.admin_delete_session(self.aldair, 99999)                                       # not found
        self.assertEqual(AuditLog.objects.count(), n)  # failed actions leave no trace

    def test_update_log_lists_what_changed(self):
        s = TrainingSession.objects.get(pk=self.boxing.pk)
        svc.admin_update_session(self.aldair, s.pk, "Boxing", "Daniyar", self.future_date, "19:00", "3", "20")
        entry = AuditLog.objects.get(action="session.update")
        self.assertIn("start_time: 18:00 -> 19:00", entry.details)
        self.assertNotIn("title:", entry.details)

    def test_cancelling_someone_elses_booking_is_logged_own_is_not(self):
        svc.book_session(self.adil.pk, self.open_session.pk)
        own = self.booking_of(self.adil, self.open_session)
        svc.cancel_booking_audited(self.adil, own.pk, is_admin=False)
        self.assertNotIn("booking.cancel", self.actions())
        svc.book_session(self.adil.pk, self.open_session.pk)
        svc.cancel_booking_audited(self.aldair, self.booking_of(self.adil, self.open_session).pk, is_admin=True)
        self.assertIn("booking.cancel", self.actions())

    def test_login_audit_rows(self):
        self.login("adil@kbtu.kz")
        self.assertNotIn("auth.admin_login", self.actions())  # members are not logged
        self.client.get("/logout")
        self.login("aldair@kbtu.kz")
        self.assertIn("auth.admin_login", self.actions())
        self.client.get("/logout")
        for _ in range(5):
            self.login("zhanibek@kbtu.kz", "bad")
        self.assertIn("security.lockout", self.actions())

    def test_audit_page_filters_and_access(self):
        svc.admin_create_session(self.aldair, "Pilates", "Aigul", self.future_date, "15:30", "8")
        svc.admin_toggle_status(self.aldair, self.adil.pk)
        self.login()  # a regular member
        self.assertIn("Access denied", self.text(self.client.get("/admin/audit", follow=True)))
        self.client.get("/logout")
        self.login("aldair@kbtu.kz")
        page = self.text(self.client.get("/admin/audit", {"type": "session"}))
        self.assertIn("Created training", page)
        self.assertNotIn("Changed membership", page)
        page = self.text(self.client.get("/admin/audit", {"q": "Pilates"}))
        self.assertIn("Pilates", page)

    def test_audit_summary_and_log_query(self):
        svc.admin_create_session(self.aldair, "Pilates", "Aigul", self.future_date, "15:30", "8")
        svc.admin_toggle_status(self.aldair, self.adil.pk)
        summary = get_audit_summary()
        self.assertEqual(summary["total"], 2)
        self.assertEqual(summary["last_24h"], 2)
        self.assertEqual(summary["top_actor"]["actor_name"], "Aldair")
        self.assertEqual({k["kind"] for k in summary["by_kind"]}, {"session", "member"})
        self.assertEqual(len(get_audit_log("session")), 1)
        self.assertEqual(len(get_audit_log("", "Adil")), 1)
        self.assertEqual(get_audit_log("nonsense"), get_audit_log(""))  # unknown kind = no filter


class StatisticsTests(GymTestCase):
    def test_totals_trainers_and_idle_members(self):
        stats = svc.get_stats()
        # core data: 5 members, 5 trainings (4 seed + open one), 2 bookings; Yoga 100% of 5 trainings
        self.assertEqual(stats["totals"]["members"], 5)
        self.assertEqual(stats["totals"]["sessions"], 5)
        self.assertEqual(stats["totals"]["bookings"], 2)
        self.assertEqual(stats["totals"]["avg_load"], 20)
        self.assertEqual(stats["trainers"][0]["trainer"], "Aigerim")
        self.assertEqual(stats["trainers"][0]["bookings"], 2)
        self.assertEqual({m.email for m in stats["idle_members"]},
                         {"adil@kbtu.kz", "zhanibek@kbtu.kz", "expired@kbtu.kz"})
        self.assertEqual(stats["sessions"][0].title, "Yoga")  # fullest first

    def test_stats_page_is_admin_only(self):
        self.login()
        self.assertIn("Access denied", self.text(self.client.get("/stats", follow=True)))
        self.client.get("/logout")
        self.login("aldair@kbtu.kz")
        page = self.text(self.client.get("/stats"))
        self.assertIn("Fullest trainings", page)
        self.assertIn("Members with no bookings", page)


class ClubLoadTests(GymTestCase):
    def setUp(self):
        super().setUp()
        TrainingSession.objects.all().delete()  # an empty timetable, so every number is ours
        self.day = date(2027, 1, 4)
        self.wd = self.day.weekday()
        self.now = timezone.make_aware(datetime.combine(self.day, time(10, 15)))

    def make(self, at, capacity, people):
        s = TrainingSession.objects.create(title="T", trainer="X", session_date=self.day, start_time=at, capacity=capacity)
        others = list(Member.objects.all()[:people])
        for m in others:
            Booking.objects.create(member=m, session=s)
        return s

    def test_two_people_are_not_a_full_club(self):
        self.make(time(10, 0), 20, 2)
        data = svc.get_club_load(now=self.now)
        self.assertEqual(data["levels"][self.wd][10 - svc.CLUB_OPEN], 1)  # 2 of 50 -> lowest segment
        self.assertEqual(data["labels"][self.wd][10 - svc.CLUB_OPEN], "Low")

    def test_scale_follows_club_capacity(self):
        self.make(time(10, 0), 20, 5)
        self.assertEqual(svc.get_club_load(now=self.now, club_capacity=10)["levels"][self.wd][4], 5)
        self.assertEqual(svc.get_club_load(now=self.now, club_capacity=50)["levels"][self.wd][4], 1)

    def test_session_covers_every_hour_it_overlaps(self):
        self.make(time(10, 30), 20, 3)  # 10:30-11:30 -> hours 10 and 11
        row = svc.get_club_load(now=self.now)["levels"][self.wd]
        i = lambda h: h - svc.CLUB_OPEN
        self.assertGreater(row[i(10)], 0)
        self.assertGreater(row[i(11)], 0)
        self.assertEqual(row[i(9)], 0)
        self.assertEqual(row[i(12)], 0)

    def test_closed_hours_are_ignored_and_now_label_closed(self):
        self.make(time(3, 0), 20, 3)
        data = svc.get_club_load(now=timezone.make_aware(datetime.combine(self.day, time(3, 0))))
        self.assertTrue(all(level == 0 for row in data["levels"] for level in row))
        self.assertEqual(data["now_label"], "Closed")

    def test_average_over_dates_of_the_same_weekday(self):
        self.make(time(10, 0), 20, 4)
        s2 = TrainingSession.objects.create(title="T", trainer="X", session_date=self.day + timedelta(days=7),
                                            start_time=time(10, 0), capacity=20)  # same weekday, 0 booked
        data = svc.get_club_load(now=self.now)
        self.assertEqual(data["people"][self.wd][10 - svc.CLUB_OPEN], 2.0)  # (4 + 0) / 2 dates

    def test_labels(self):
        self.assertEqual([svc.load_label(x) for x in (0, 1, 3, 4, 6, 7, 10)],
                         ["No bookings", "Low", "Low", "Medium", "Medium", "High", "High"])


class TestsPageAndSetupTests(GymTestCase):
    def test_tests_page_parses_unittest_output(self):
        fake = ("test_a (gym.tests.t.Cls.test_a) ... ok\n"
                "test_b (gym.tests.t.Cls.test_b)\nDoc of b ... FAIL\n"
                "test_c (gym.tests.t.Other.test_c) ... ok\n\nRan 3 tests in 0.1s\n\nFAILED (failures=1)\n")
        self.login("aldair@kbtu.kz")
        with mock.patch("gym.views.subprocess.run", return_value=SimpleNamespace(stdout=fake, stderr="")):
            page = self.text(self.client.get("/tests"))
        self.assertIn("Tests: 2 / 3 passed", page)
        self.assertIn("gym.tests.t.Cls", page)
        self.assertIn("Doc of b", page)
        self.assertIn("FAILED (failures=1)", page)

    def test_tests_page_is_admin_only(self):
        self.login()
        self.assertIn("Access denied", self.text(self.client.get("/tests", follow=True)))

    def test_all_pages_render_for_admin(self):
        self.login("aldair@kbtu.kz")
        for url in ("/", "/admin", "/stats", "/admin/audit"):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)
        self.client.get("/logout")
        for url in ("/login", "/register", "/forgot-password"):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_home_search_and_upcoming_filter(self):
        self.login()
        page = self.text(self.client.get("/"))  # first visit = upcoming only
        self.assertIn("Testing Session", page)
        self.assertNotIn("Yoga (past)", page)
        page = self.text(self.client.get("/", {"q": "yoga"}))  # q given, no 'upcoming' -> all, filtered
        self.assertIn("Yoga (past)", page)
        self.assertNotIn("Testing Session", page)

    def test_seed_command_is_idempotent(self):
        out = StringIO()
        call_command("seed_demo", "--core", stdout=out)
        self.assertIn("already has data", out.getvalue())  # setUp already seeded
        self.assertEqual(Member.objects.count(), 5)

    def test_django_system_check_passes(self):
        call_command("check")

    def test_migrations_are_committed(self):
        """Fails if a model was changed but `makemigrations` was not run (Render would crash)."""
        call_command("makemigrations", "--check", "--dry-run", verbosity=0)


class PasswordRuleTests(GymTestCase):
    def test_check_password_strength(self):
        self.assertIsNone(svc.check_password_strength("abcd1234"))
        self.assertIn("at least 8", svc.check_password_strength("abc12"))
        self.assertIn("letter", svc.check_password_strength("12345678"))
        self.assertIn("digit", svc.check_password_strength("abcdefgh"))
        self.assertIn("at least 8", svc.check_password_strength(None))

    def test_unlock_member_clears_counter_and_lock(self):
        for _ in range(5):
            svc.authenticate_with_status("adil@kbtu.kz", "bad")
        self.adil.refresh_from_db()
        self.assertTrue(self.adil.is_locked)
        self.assertTrue(svc.unlock_member(self.adil.pk)[0])
        self.adil.refresh_from_db()
        self.assertFalse(self.adil.is_locked)
        self.assertEqual(self.adil.failed_attempts, 0)
        self.assertEqual(svc.unlock_member(99999)[1], "Member not found.")
