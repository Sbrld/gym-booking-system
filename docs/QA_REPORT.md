# QA & Test Coverage Report

**Project:** Gym Booking System (Django 5.2 + SQLite)  
**Environment:** Python `3.13.1`, Django `5.2.20`, `coverage 7.18.0`, SQLite (`BEGIN IMMEDIATE`)  
**Execution Date:** 2026-12-03  
**Overall Result:** **88 / 88 tests PASSED (100%)** — **98% combined branch & line coverage**

---

## 1. Test Suite Summary

All automated tests live under `gym/tests/` and are executed both via CLI (`python manage.py test -v 2`) and via the admin in-app test runner (`GET /tests`, which spawns `manage.py test -v 2 --noinput` against an isolated database and renders grouped results).

| Module | Test Class (`/tests` Group) | Category / Scope | Test Methods | Status |
|---|---|---|---:|---|
| `gym.tests.test_http_flows` | `GymBookingTests` | End-to-end HTTP flows: booking, duplicate/full/expired/past checks, cancellation, registration, admin trainings, wallet top-up, RBAC, lockout, password reset, CSRF, occupancy UI | 31 | PASS |
| `gym.tests.test_http_flows` | `AdminUnlockHttpTests` | Admin account unlock flow, RBAC on unlock, `member.unlock` audit trail, password strength on reset | 5 | PASS |
| `gym.tests.test_services` | `ValidationTests` | Service-level boundary & negative validation for wallet top-up and session fields | 4 | PASS |
| `gym.tests.test_services` | `PaymentAndRoleTests` | Atomic rollback on payment failure, last-seat guard, deleted-session payment retention, revenue overview math, last-admin guard, lockout reset, expired reset token | 7 | PASS |
| `gym.tests.test_services` | `AuditLogTests` | Admin action logging only on success, field-diff formatting, login/lockout audit entries, `/admin/audit` filtering & RBAC | 6 | PASS |
| `gym.tests.test_services` | `StatisticsTests` | `/stats` SQL `JOIN + GROUP BY` accuracy (totals, fullest sessions, trainer rankings, idle members) and admin-only access | 2 | PASS |
| `gym.tests.test_services` | `ClubLoadTests` | Weekday/hour occupancy estimation, capacity scaling, multi-hour overlap, closed hours, multi-week averaging | 6 | PASS |
| `gym.tests.test_services` | `TestsPageAndSetupTests` | `/tests` output parser & RBAC, page render smoke checks, search/upcoming filter, `seed_demo` idempotency, `manage.py check`, `makemigrations --check` | 7 | PASS |
| `gym.tests.test_services` | `PasswordRuleTests` | Password complexity (`8+` chars, letter + digit) and `unlock_member` counter reset | 2 | PASS |
| `gym.tests.test_stage1_models` | `SeedAndConstraintTests` | Core seed counts, DB `UniqueConstraint` & `CheckConstraint` enforcement, `ON DELETE CASCADE` + payment retention | 6 | PASS |
| `gym.tests.test_stage1_models` | `AuditLogTests` | Append-only `AuditLog` enforcement at both Django model layer (`RuntimeError`) and SQLite trigger layer (`DatabaseError`) | 2 | PASS |
| `gym.tests.test_stage1_models` | `ExtendedSeedTests` | Deterministic 2-week extended timetable seed consistency (35 members, no overbooked sessions, non-negative balances) | 1 | PASS |
| `gym.tests.test_security` | `SecurityAndNegativeTests` | Strict CSRF (`403`) across all 13 `POST` endpoints, stored & reflected XSS escaping, CSV export RBAC & headers, CSV formula injection neutralization, `< 2h` 50% vs `>= 2h` / admin 100% cancellation policy, calendar/time/money/non-int boundaries, `Payment` DB constraints | 8 | PASS |
| `gym.tests.test_security` | `ConcurrencySafetyTests` | Multithreaded barrier tests (4 concurrent booking threads on `capacity=1` and 4 concurrent cancellation threads on 1 booking) on file-backed SQLite (`BEGIN IMMEDIATE`) | 1 | PASS |
| **TOTAL** | **14 Test Groups** | **Full Functional, Security, Boundary & Concurrency Suite** | **88** | **100% PASS** |

---

## 2. Code Coverage (`coverage.py` Branch + Line Report)

Command executed:

```powershell
.\.venv\Scripts\python.exe -m coverage run --branch manage.py test -v 2
.\.venv\Scripts\python.exe -m coverage report -m
```

Actual output:

```text
Name                                   Stmts   Miss Branch BrPart  Cover   Missing
----------------------------------------------------------------------------------
accounts\admin.py                         11      0      0      0   100%
accounts\apps.py                           4      0      0      0   100%
accounts\models.py                        64      0      2      0   100%
config\asgi.py                             4      0      0      0   100%
config\settings.py                        37      2      6      3    88%   28-29, 72->74, 105->exit
config\urls.py                             3      0      0      0   100%
config\wsgi.py                             4      0      0      0   100%
gym\admin.py                              21      0      0      0   100%
gym\apps.py                               20      2      6      2    85%   20, 24
gym\audit.py                              25      0      6      0   100%
gym\constants.py                          10      0      0      0   100%
gym\management\commands\seed_demo.py      21      0      4      1    96%   29->32
gym\models.py                             70      0      2      0   100%
gym\seed.py                               69      0     24      1    99%   42->45
gym\seed_data.py                           8      0      0      0   100%
gym\services.py                          484      5    178      3    99%   121-122, 165, 223, 394, 424->443
gym\urls.py                                3      0      0      0   100%
gym\views.py                             204      0     28      1    99%   83->85
----------------------------------------------------------------------------------
TOTAL                                   1062      9    256     11    98%
```

### Coverage Metrics Breakdown
- **Line (Statement) Coverage:** `1,053 / 1,062` = **99.15%**
- **Branch Coverage:** `245 / 256` = **95.70%**
- **Combined Coverage (`coverage.py --branch`):** **98%** (exceeds the `>= 85–90%` target)
- **Remaining 9 uncovered statements:** Render-only environment variable branch (`RENDER_EXTERNAL_HOSTNAME` in `config/settings.py`), non-SQLite vendor guard in `gym/apps.py`, and defensive `IntegrityError` / `select_for_update` race fallbacks in `gym/services.py` where pre-checks already caught invalid states.

---

## 3. Security, Concurrency & Data-Integrity Risk Matrix

| Risk / Threat | Failure Mode if Unmitigated | Mitigation Implemented | Verification Evidence |
|---|---|---|---|
| **TOCTOU Overbooking** | Two members concurrently pass `taken < capacity` on the last seat and both book. | SQLite `OPTIONS: {"transaction_mode": "IMMEDIATE", "timeout": 20}` serializes write transactions before reads inside `transaction.atomic()`. | `ConcurrencySafetyTests.test_concurrent_booking_last_spot_and_concurrent_cancellation` (4 threads race for 1 spot -> 1 booked, 3 rejected cleanly). |
| **Double-Refund on Cancel** | Duplicate/concurrent `POST /cancel` credits wallet twice for one booking. | `Booking` deleted and `Payment` locked with `select_for_update(status='paid')` inside `BEGIN IMMEDIATE` transaction; status transitions to `'refunded'` or `'partial_refund'`. | `ConcurrencySafetyTests` (4 concurrent cancel threads -> exactly 1 refund) & `SecurityAndNegativeTests.test_boundary_values_for_sessions_topup_and_non_integer_ids`. |
| **Late-Cancel Abuse vs Member Fairness** | Last-minute member cancellations leave empty seats; conversely, admin rescheduling could unfairly penalize members. | `< 2h` member cancellations receive a `50%` `partial_refund` (`LATE_CANCEL_HOURS=2`, `LATE_CANCEL_REFUND_RATE=0.5`), while `is_admin=True` cancellations always issue `100%` `refunded`. | `SecurityAndNegativeTests.test_late_cancellation_policy_member_50pct_vs_early_100pct_vs_admin_100pct`. |
| **CSRF Attacks** | Cross-origin malicious site triggers state-changing `POST` actions (`/book`, `/cancel`, `/topup`, `/admin/*`). | `CsrfViewMiddleware` enabled globally; `{% csrf_token %}` present on every form; `@require_POST` on action routes. | `SecurityAndNegativeTests.test_strict_csrf_enforced_on_all_*` verifies `403` on missing/forged tokens across all 13 `POST` routes. |
| **Stored & Reflected XSS** | `<script>` or `<img onerror=...>` in session titles, trainer names, member names, or `?q=` executes JS in victim browsers. | Django Template Language (DTL) auto-escaping enabled across all templates; `json_script` filter used safely for chart JSON data. | `SecurityAndNegativeTests.test_xss_payloads_in_session_and_member_names_are_escaped` checks `/`, `/admin`, `/admin/audit`, and `/stats`. |
| **CSV Formula Injection** | Exported CSV opened in Excel/LibreOffice executes formulas starting with `=`, `+`, `-`, `@`, `\t`, or `\r`. | `_csv_safe(val)` prefixes strings starting with any formula trigger character with `'`; applied to every cell in `payments.csv`, `bookings.csv`, and `audit.csv`. | `SecurityAndNegativeTests.test_csv_formula_injection_neutralized_in_helper_and_exports`. |
| **Brute-Force Login & Lockout DoS** | Automated password guessing compromises accounts; locked legitimate users need recovery. | PBKDF2 hashing + 8-char alphanumeric password policy + 5-failure / 15-minute lockout (`security.lockout` logged) + admin unlock (`POST /admin/member/unlock`) & password reset. | `GymBookingTests.test_27`, `AdminUnlockHttpTests.test_32`..`test_36`. |
| **Stale Cookie Privilege Escalation** | Demoted admin or deleted user retains session cookie and accesses `/admin` or `/admin/export/*.csv`. | `AuthenticationMiddleware` loads `Member` from DB per request; `@admin_required` checks live `request.user.is_admin`. | `GymBookingTests.test_25_stale_session_role_rejected_after_db_demotion`, `test_26_deleted_user_session_cleared_and_redirected`, `SecurityAndNegativeTests.test_csv_exports_enforced_rbac_and_headers`. |
| **Audit Log Tampering** | Compromised code or manual SQL edits/deletes historical admin audit records. | `AuditLog.save()` / `delete()` raise `RuntimeError` on updates/deletes, backed by SQLite `BEFORE UPDATE` and `BEFORE DELETE` `RAISE(ABORT)` triggers installed on `post_migrate`. | `test_stage1_models.AuditLogTests.test_log_action_and_append_only`. |

---

## 4. CI/CD Automation (`.github/workflows/tests.yml`)

Every `push` and `pull_request` targeting `main` runs an automated Ubuntu + Python `3.13` pipeline in `.github/workflows/tests.yml`:

1. **Dependency & Static Asset Build:** Installs `requirements-dev.txt` (`Django 5.2`, `gunicorn`, `whitenoise`, `coverage`) and runs `python manage.py collectstatic --noinput`.
2. **Schema & Migration Gate:** Runs `python manage.py check` and `python manage.py makemigrations --check --dry-run` to block unmigrated model changes before Render deployment.
3. **Full Test Suite & Coverage Gate:** Executes `python -m coverage run --branch manage.py test -v 2 --noinput` followed by `python -m coverage report -m --fail-under=85`.
4. **Demo Seed & In-App `/tests` Verification:** Runs `python manage.py seed_demo --reset`, authenticates as admin via Django's `Client`, invokes `GET /tests`, and exits non-zero if any reported test fails.
