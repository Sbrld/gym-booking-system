"""Shared fixture: the small core demo data + one open training, like setUp() in the Flask tests."""
from datetime import time, timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from accounts.models import Member
from gym.models import Booking, TrainingSession
from gym.seed import seed_db


class GymTestCase(TestCase):
    def setUp(self):
        seed_db(extended=False)  # 5 members (password 1234), 4 trainings, Yoga is full
        self.aldair = Member.objects.get(email="aldair@kbtu.kz")      # admin
        self.iskander = Member.objects.get(email="iskander@kbtu.kz")
        self.adil = Member.objects.get(email="adil@kbtu.kz")
        self.zhanibek = Member.objects.get(email="zhanibek@kbtu.kz")
        self.expired = Member.objects.get(email="expired@kbtu.kz")
        self.yoga, self.boxing, self.fitness, self.past_yoga = list(TrainingSession.objects.order_by("pk"))
        # safely in the future, even when tests run at night
        self.future_date = (timezone.localdate() + timedelta(days=10)).isoformat()
        self.open_session = TrainingSession.objects.create(
            title="Testing Session", trainer="Trainer",
            session_date=timezone.localdate() + timedelta(days=10), start_time=time(12, 0), capacity=2)

    # ---- helpers ----
    def login(self, email="adil@kbtu.kz", password="1234"):
        return self.client.post("/login", {"email": email, "password": password})

    def book(self, session_id):
        return self.client.post("/book", {"session_id": str(session_id)}, follow=True)

    def cancel(self, booking_id, **extra):
        data = {"booking_id": str(booking_id)}
        data.update(extra)
        return self.client.post("/cancel", data, follow=True)

    def register(self, name, email, password):
        return self.client.post("/register", {"name": name, "email": email, "password": password}, follow=True)

    @staticmethod
    def text(response):
        return response.content.decode()

    @staticmethod
    def count_bookings(member, session):
        return Booking.objects.filter(member=member, session=session).count()

    @staticmethod
    def booking_of(member, session):
        return Booking.objects.get(member=member, session=session)

    @staticmethod
    def balance_of(member):
        return Member.objects.get(pk=member.pk).balance

    def is_logged_in(self):
        return "_auth_user_id" in self.client.session
