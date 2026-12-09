# Gym Booking System (Django)

**Live demo:** https://gym-booking-system-rzzh.onrender.com/
(Render Free tier: the first open after inactivity takes about a minute; data resets on restart.)

Demo logins (password `1234`): `aldair@kbtu.kz` (admin), `adil@kbtu.kz` (member).

Gym class scheduling with payments, refunds, roles, an append-only audit log and occupancy charts.
Django 5.2 + SQLite. Details: [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md). Deployment: [DEPLOY.md](DEPLOY.md).

# Gym Booking System ADAI

- **Lecture time:** Thursday, 08:00-11:00
- **Group number and name:** 5 - ADAI
- **Team number:** 5
- **Project name:** Gym Booking System ADAI

## Team

| Student ID | GitHub username | My contribution |
|------------|-----------------|---|
| 24B031706  | Bektemissov     | Database and admin tools: schema rules (CHECK, foreign keys, CASCADE), seed data, schema check, admin audit log, statistics page, club occupancy chart, 22 tests |
| 24B031982  | Sbrld           | Testing: 20 test functions (page `/tests`, group 1) |
| 24B031759  | adilesentay1306 | Booking cancellation, rejection messages, base application, UI texts and style |
| 24B032157  | zhanibek11      | Registration, login, roles; admin: create, change, delete trainings |
| 24B031869  | TorezhanMailybay| Search, "My bookings", badges, upcoming filter, 10 user-case tests |

## What the system does

Gym Booking System is a web application for a gym. Members register, log in, search training sessions, book a free place and cancel with an automatic refund. Administrators create, change and delete trainings, manage members, and see statistics, a club occupancy chart and an audit log of all admin actions.

Main features:

- Registration, login, password reset, lockout after 5 wrong passwords, CSRF protection, roles (member / admin)
- Search by title or trainer, "Upcoming only" filter, "My bookings"
- Booking with checks: active membership, session in the future, no duplicate booking, free place, enough balance
- Cancellation with automatic refund; balance top-up and payment history
- Admin panel: trainings, members (status, role), payments overview
- Admin audit log (`/admin/audit`): every admin action is saved and cannot be edited or deleted (database triggers)
- Statistics page (`/stats`) and club occupancy chart by weekday and hour on the main page
- Database protected by rules (CHECK constraints, foreign keys, ON DELETE CASCADE)
- 75 automated tests in the browser (page `/tests`) and a schema check (`python app.py --check`)

## Status of the 4 demo components

| Component | Status | Details |
|---|---|---|
| 5 or more functions | Works | Register / login, search, book, cancel with refund, balance and payments, admin trainings, admin members, audit log, statistics, occupancy chart |
| Multi-language | Works | English, Russian and Kazakh. EN / RU / KK switch in the header (cookie, default English); translations are in `locale/` (compiled `.mo` files are committed) |
| Search | Works | Search by title or trainer, "Upcoming only" filter |
| Admin panel | Works | `/admin` (trainings, members, payments), `/stats`, `/admin/audit` |

## How to run

You need Python 3.10 or newer and pip. TODO: check that the folder names below match the repository.

**Windows (PowerShell):**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cd src
python app.py
```

**macOS / Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cd src
python3 app.py
```

Open http://127.0.0.1:5000 in the browser. The database `gym.db` is created by itself with demo data (35 members, a two-week timetable, bookings and payments).

If port 5000 is busy on macOS (AirPlay Receiver), turn it off in System Settings or start the app with `PORT=5001 python3 app.py`.

**Demo accounts (demo data only, no real passwords):**

| Role | Email | Password |
|---|---|---|
| Member | adil@kbtu.kz | 1234 |
| Admin | aldair@kbtu.kz | 1234 |

**Useful commands:**

```bash
python app.py --reset   # delete gym.db and create it again from the seed data
python app.py --check   # check that gym.db matches the schema (CHECK rules, foreign keys, audit log)
```

To run the tests, log in and open http://127.0.0.1:5000/tests. All 75 tests should pass.

**Settings** (optional environment variables, see `.env.example`): `FLASK_SECRET_KEY`, `DATABASE_PATH`, `PORT`, `HOST`, `FLASK_DEBUG`.

## Repository structure

```text
src/            application code (app.py)
seed/           demo data (TODO: describe; the data is created by SEED_* and seed_extended() in app.py)
docs/           documents and diagrams
.env.example    example settings (no real secrets)
.gitignore
AI_USAGE.md     which AI tools were used, for what, and what we checked or changed
requirements.txt
```

## Documents (docs/)

- Aim and objectives: (`docs/aim_and_objectives.md`)
- Competitor analysis: (`docs/competitors.md`)
- SWOT: (`docs/swot.md`)
- Use-case diagram: `docs/use_case_diagram.png`
- ER diagram: `docs/er_diagram.png`
- Architecture diagram: `docs/architecture.png`

## AI use

See [AI_USAGE.md](AI_USAGE.md). The code was written with AI help; the `DONE BY` comments in `src/app.py` show which team member is responsible for each part.

## Security

The repository contains no real passwords or API keys. The demo password above and the default `FLASK_SECRET_KEY` are for demo only; real values go into a local `.env` file that is not committed.

