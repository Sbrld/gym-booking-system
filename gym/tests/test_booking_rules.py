"""Tests for the extra booking rules: cancellation deadline and time conflicts."""
from datetime import timedelta

from django.utils import timezone

from gym import services as svc
from decimal import Decimal

from gym.constants import LATE_CANCEL_HOURS
from gym.models import Booking, Payment, PaymentStatus, TrainingSession

from .base import GymTestCase


class BookingRulesTests(GymTestCase):
    def make_session(self, hours_from_now, title="Rule Session"):
        start = timezone.localtime(timezone.now() + timedelta(hours=hours_from_now))
        return TrainingSession.objects.create(
            title=title, trainer="Trainer", session_date=start.date(),
            start_time=start.time().replace(second=0, microsecond=0), capacity=5)

    def test_late_cancel_gives_partial_refund(self):
        sess = self.make_session(LATE_CANCEL_HOURS - 1)
        self.assertTrue(svc.book_session(self.adil.pk, sess.pk)[0])
        after_booking = self.balance_of(self.adil)
        ok, msg = svc.cancel_booking(self.adil.pk, self.booking_of(self.adil, sess).pk)
        self.assertTrue(ok, msg)
        self.assertIn("late-cancellation", msg)
        payment = Payment.objects.get(member=self.adil, session_id=sess.pk)
        self.assertEqual(payment.status, PaymentStatus.PARTIAL_REFUND)
        self.assertEqual(self.balance_of(self.adil), after_booking + payment.refund_amount)
        self.assertEqual(payment.refund_amount, payment.amount / 2)

    def test_member_can_cancel_before_deadline(self):
        sess = self.make_session(LATE_CANCEL_HOURS + 3)
        svc.book_session(self.adil.pk, sess.pk)
        ok, msg = svc.cancel_booking(self.adil.pk, self.booking_of(self.adil, sess).pk)
        self.assertTrue(ok, msg)
        self.assertEqual(self.count_bookings(self.adil, sess), 0)
        payment = Payment.objects.get(member=self.adil, session_id=sess.pk)
        self.assertEqual(payment.status, PaymentStatus.REFUNDED)  # full refund

    def test_admin_cancel_inside_window_is_full_refund(self):
        sess = self.make_session(LATE_CANCEL_HOURS - 1)
        svc.book_session(self.adil.pk, sess.pk)
        ok, msg = svc.cancel_booking(self.aldair.pk, self.booking_of(self.adil, sess).pk, is_admin=True)
        self.assertTrue(ok, msg)
        self.assertEqual(Payment.objects.get(member=self.adil, session_id=sess.pk).status, PaymentStatus.REFUNDED)

    def test_my_bookings_shows_late_flag_and_deadline(self):
        early, late = self.make_session(LATE_CANCEL_HOURS + 5, "Early"), self.make_session(LATE_CANCEL_HOURS - 1, "Late")
        svc.book_session(self.adil.pk, early.pk)
        svc.book_session(self.adil.pk, late.pk)
        rows = {r["title"]: r for r in svc.get_member_bookings(self.adil.pk)}
        self.assertFalse(rows["Early"]["is_late_cancel"])
        self.assertTrue(rows["Late"]["is_late_cancel"])
        self.assertIn("cancel_deadline", rows["Early"])

    def test_cannot_book_two_sessions_at_the_same_time(self):
        first = self.make_session(30, "First")
        second = TrainingSession.objects.create(
            title="Second", trainer="Other", session_date=first.session_date,
            start_time=first.start_time, capacity=5)
        self.assertTrue(svc.book_session(self.adil.pk, first.pk)[0])
        ok, msg = svc.book_session(self.adil.pk, second.pk)
        self.assertFalse(ok)
        self.assertIn("Time conflict", msg)
        self.assertEqual(Booking.objects.filter(member=self.adil, session=second).count(), 0)

    def test_other_member_can_book_the_same_time(self):
        sess = self.make_session(30)
        self.assertTrue(svc.book_session(self.adil.pk, sess.pk)[0])
        self.assertTrue(svc.book_session(self.zhanibek.pk, sess.pk)[0])


class WeekCalendarTests(GymTestCase):
    def test_calendar_page_renders_and_marks_booked_session(self):
        self.login()
        self.book(self.open_session.pk)
        week = (self.open_session.session_date - timezone.localdate()).days // 7 + 1
        page = self.text(self.client.get(f"/?week={week}"))
        self.assertIn("Weekly calendar", page)
        self.assertIn("Testing Session", page)
        self.assertIn("Booked", page)

    def test_calendar_week_offset_is_clamped(self):
        cal = svc.get_week_calendar(self.adil.pk, 99999)
        self.assertEqual(cal["offset"], 52)
        self.assertEqual(len(cal["days"]), 7)

    def test_calendar_starts_on_monday(self):
        cal = svc.get_week_calendar(self.adil.pk, 0)
        self.assertEqual(cal["monday"].weekday(), 0)
