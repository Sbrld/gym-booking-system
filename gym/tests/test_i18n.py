"""Language switching (English / Russian / Kazakh) and Cyrillic-safe search."""
from datetime import date, time, timedelta

from django.conf import settings
from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from accounts.models import Member
from gym import services as svc
from gym.models import TrainingSession


def _lang_cookie(client, code):
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = code


class LanguageSwitchTests(TestCase):
    def test_default_is_english_even_if_browser_asks_for_russian(self):
        r = self.client.get(reverse("login"), HTTP_ACCEPT_LANGUAGE="ru")
        self.assertContains(r, 'lang="en"')
        self.assertContains(r, "Log in")

    def test_set_language_stores_cookie_and_switches_pages(self):
        r = self.client.post(reverse("set_language"), {"language": "ru", "next": reverse("login")})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.client.cookies[settings.LANGUAGE_COOKIE_NAME].value, "ru")
        page = self.client.get(reverse("login"))
        self.assertContains(page, 'lang="ru"')
        self.assertContains(page, "Войти")
        self.assertNotContains(page, ">Log in<")

    def test_kazakh_page(self):
        _lang_cookie(self.client, "kk")
        page = self.client.get(reverse("register"))
        self.assertContains(page, 'lang="kk"')
        self.assertContains(page, "Аккаунт жасау")

    def test_unknown_language_falls_back_to_english(self):
        _lang_cookie(self.client, "de")
        self.assertContains(self.client.get(reverse("login")), 'lang="en"')

    def test_get_does_not_change_language(self):
        r = self.client.get(reverse("set_language"), {"language": "ru"})
        self.assertNotIn(settings.LANGUAGE_COOKIE_NAME, r.cookies)

    def test_open_redirect_is_blocked(self):
        r = self.client.post(reverse("set_language"), {"language": "kk", "next": "https://evil.example/"})
        self.assertEqual(r.status_code, 302)
        self.assertFalse(r["Location"].startswith("https://evil.example"))

    def test_all_catalogs_translate_every_message(self):
        from gym.context_processors import JS_STRINGS
        for lang in ("ru", "kk"):
            with translation.override(lang):
                for s in JS_STRINGS:
                    self.assertNotEqual(translation.gettext(s), s, f"{lang}: {s}")

    def test_plural_forms_russian(self):
        with translation.override("ru"):
            f = lambda n: translation.ngettext("%(n)s training", "%(n)s trainings", n) % {"n": n}
            self.assertEqual(f(1), "1 тренировка")
            self.assertEqual(f(2), "2 тренировки")
            self.assertEqual(f(5), "5 тренировок")
            self.assertEqual(f(21), "21 тренировка")
            self.assertEqual(f(11), "11 тренировок")


class ServiceMessagesTranslatedTests(TestCase):
    def test_error_messages_follow_active_language(self):
        with translation.override("ru"):
            ok, msg = svc.register_member("", "a@b.c", "abc12345")
            self.assertFalse(ok)
            self.assertEqual(msg, "Укажите имя.")
        with translation.override("en"):
            self.assertEqual(svc.register_member("", "a@b.c", "abc12345")[1], "Name is required.")

    def test_lockout_is_still_detected_in_other_languages(self):
        _lang_cookie(self.client, "ru")
        Member.objects.create_user(email="u@x.kz", name="U", password="pass1234")
        for _ in range(5):
            self.client.post(reverse("login"), {"email": "u@x.kz", "password": "bad"})
        from gym.models import AuditLog
        self.assertTrue(AuditLog.objects.filter(action="security.lockout").exists())


class CyrillicSearchTests(TestCase):
    def setUp(self):
        d = date.today() + timedelta(days=3)
        TrainingSession.objects.create(title="Йога", trainer="Айгерим", session_date=d, start_time=time(10, 0), capacity=5, price=10)
        TrainingSession.objects.create(title="Boxing", trainer="Олжас", session_date=d, start_time=time(12, 0), capacity=5, price=10)

    def test_case_insensitive_cyrillic_search(self):
        self.assertEqual([s.title for s in svc.search_sessions("йога")], ["Йога"])
        self.assertEqual([s.title for s in svc.search_sessions("ЙОГА")], ["Йога"])
        self.assertEqual([s.title for s in svc.search_sessions("олж")], ["Boxing"])

    def test_latin_search_still_works(self):
        self.assertEqual([s.title for s in svc.search_sessions("BOX")], ["Boxing"])
        self.assertEqual(len(svc.search_sessions("")), 2)
