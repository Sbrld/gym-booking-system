# Gym Booking System (Django)

**Live demo:** https://gym-booking-system-rzzh.onrender.com/
(Render Free tier: the first open after inactivity takes about a minute; data resets on restart.)

Demo logins (password `1234`): `aldair@kbtu.kz` (admin), `adil@kbtu.kz` (member).

Gym class scheduling with payments, refunds, roles, an append-only audit log and occupancy charts.
Django 5.2 + SQLite. Details: [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md). Deployment: [DEPLOY.md](DEPLOY.md).

## Run locally (Windows PowerShell)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```
Open http://127.0.0.1:8000/ and log in as `aldair@kbtu.kz` (admin) or `adil@kbtu.kz`, password `1234`.

## Tests
```powershell
python manage.py test -v 2
```
