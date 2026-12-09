# Gym Booking System - project context (Django version)

Class scheduling for a gym: members book trainings and pay from a wallet balance, admins manage
trainings and members, everything admins do is written to an append-only audit log.
Migrated from Flask + raw SQLite to **Django 5.2 + SQLite** (the old code is in `legacy_flask/`).

## Stack
Python 3.13, Django 5.2 (ORM, migrations, auth, sessions, CSRF), standard Django templates (DTL),
SQLite, Gunicorn + WhiteNoise, deployed on Render (`render.yaml`).

## Structure
```
manage.py
config/            settings.py, urls.py, wsgi.py
accounts/          Member (custom user: e-mail login, role, balance, lockout fields), PasswordReset
gym/
  models.py        TrainingSession, Booking, Payment, AuditLog
  services.py      ALL business logic (login lockout, booking, cancel/refund, top-up, admin actions, stats, club load)
  audit.py         log_action, audit queries, AUDIT_KINDS / AUDIT_ACTIONS
  views.py, urls.py
  seed.py, seed_data.py, management/commands/seed_demo.py
  tests/           test_http_flows.py (36 tests), test_services.py (34 tests), test_stage1_models.py (9 tests),
                   test_security.py (9 security, boundary & multithreaded concurrency tests)
templates/         base.html, index.html, admin_dashboard.html, stats.html, audit_log.html, tests.html, 404/500, _partials
gym/static/gym/    app.css (design tokens + all styles, light/dark), app.js (progressive enhancement), fonts/, icons
scripts/, design-review/   dev-only UI tooling (Playwright screenshots, axe, smoke test) and the redesign notes
docs/              RTM.md (Requirements Traceability Matrix), QA_REPORT.md (QA & Test Coverage Report)
.github/workflows/ tests.yml (Python 3.13 CI: collectstatic, check, makemigrations --check, coverage, /tests)
legacy_flask/      the original app.py and test_app.py (reference only)
```

## URLs (same paths as the Flask version)
`/` sessions + wallet + my bookings/payments, `/login`, `/register`, `/forgot-password`,
`/reset-password/<token>`, `/logout`, `POST /topup /book /cancel`,
admin only: `/admin`, `POST /admin/session/{create,update,delete}`, `POST /admin/member/{toggle-status,toggle-role,unlock}`,
`GET /admin/export/{payments.csv,bookings.csv,audit.csv}`, `/stats`, `/admin/audit`, `/tests`. Django's own admin site: `/django-admin/`.

## Business rules (gym/services.py)
- Booking checks in this order: membership active -> training in the future -> not already booked ->
  free place -> enough balance. Balance, booking and payment are written in one transaction.
- Cancel: the Booking row is DELETED (so the person can book again), and money returns to the balance:
  - Member cancels `>= 2h` before `starts_at` (`LATE_CANCEL_HOURS = 2`): **100% refund**, `Payment.status = 'refunded'`, `refund_amount = amount`.
  - Member cancels `< 2h` before `starts_at`: **50% partial refund** (`LATE_CANCEL_REFUND_RATE = 0.5`), `Payment.status = 'partial_refund'`, `refund_amount = round(amount * 0.5, 2)`; `< 2h left: 50% refund` warning badge is shown on `/`.
  - Admin cancels any booking (`is_admin=True`): **100% refund** (`status = 'refunded'`, `refund_amount = amount`) and logged (`booking.cancel`).
  - Past trainings cannot be cancelled.
- Admin CSV exports (`/admin/export/{payments,bookings,audit}.csv`): `text/csv; charset=utf-8` attachments protected by `@admin_required`, `@require_GET`, and `_csv_safe()` formula-injection neutralization (prefixes leading `=`, `+`, `-`, `@`, `\t`, `\r` with `'`).
- Login: 5 wrong passwords -> locked for 15 minutes (the correct password is refused too while locked).
- Password reset: single-use token, 30 minutes; no SMTP, so the link is shown on the page (demo).
- Password rules (registration and reset): at least 8 characters, one letter and one digit (`check_password_strength`).
  Demo accounts keep the password `1234` (created by the seed, not by registration). Registration: e-mail is stored lowercase.
- Admin can unlock a locked account (or reset its failed-attempts counter) on `/admin`; the action is written to the audit log (`member.unlock`).
- Roles: `member`, `admin`. The last admin cannot be demoted. Role is read from the database on every request.
- Admin capacity cannot be lower than the confirmed bookings of that training.

## Database rules
CHECK constraints (status, role, capacity > 0, price >= 0, amount >= 0, audit action has a dot),
UNIQUE(member, session), ON DELETE CASCADE for bookings; Payment.session_id and AuditLog.actor_id have
no foreign key on purpose (history survives deletes). AuditLog is append-only: model guard + SQLite triggers
created after every `migrate` (gym/apps.py). Money = DecimalField. Every `atomic()` starts BEGIN IMMEDIATE.

## Commands
```
python manage.py makemigrations accounts gym   # only after model changes; commit the migration files
python manage.py migrate
python manage.py seed_demo [--core] [--reset]  # demo data (idempotent); --reset recreates gym.db
python manage.py runserver
python manage.py test -v 2                     # all 88 tests
python -m coverage run --branch manage.py test # run with branch coverage (pip install -r requirements-dev.txt)
python -m coverage report -m                   # 98% combined coverage report
python manage.py check                         # Django system check
python manage.py makemigrations --check        # verify no unmigrated model changes
python manage.py createsuperuser               # for /django-admin/
```
Demo logins (password `1234`): aldair@kbtu.kz (admin), iskander@, adil@, zhanibek@, expired@ (expired membership).

## Tests & QA
`test_http_flows.py` = 36 HTTP tests (31 ported + 5 admin unlock / password strength tests). `test_services.py` (34 tests)
covers validation, payments, atomicity, roles, audit log, statistics, club occupancy, `/tests`, and migration checks.
`test_stage1_models.py` (9 tests) covers DB constraints, append-only triggers, and deterministic demo seeds.
`test_security.py` (9 tests) covers strict CSRF across all 13 POST endpoints, XSS escaping, CSV export RBAC & formula-injection
neutralization, `< 2h` late-cancellation refund boundaries, and multithreaded concurrency (`BEGIN IMMEDIATE`).
See `docs/RTM.md` and `docs/QA_REPORT.md` for full traceability and coverage metrics (98% branch+line coverage).
The `/tests` page (admin only) runs `manage.py test` and shows all 88 results. CI runs automatically via `.github/workflows/tests.yml`.

## Who wrote what (from the Flask code comments)
Zhanibek: auth, trainings admin, RBAC. Adil: booking messages, cancellation. Torezhan: search and occupancy.
Iskander: audit log, statistics, club-occupancy chart, extended demo data. Aldair: the in-app tests.

## Known limits
Free Render tier = ephemeral disk (gym.db resets on restart; seed_demo refills it). One Gunicorn worker.
GET /logout (as in the original). Demo password rules. No e-mail sending.
