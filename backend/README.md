# IPMS-SEP backend

FastAPI + SQLAlchemy + SQLite (v1). Data comes from the IP DBMS Excel export (never commit it).

## First-time setup (Windows, from `backend/`)

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\alembic upgrade head      # create the database tables
.venv\Scripts\python -m app.ipdbms "export.xlsx"           # preview an IP DBMS export
.venv\Scripts\python -m app.ipdbms "export.xlsx" --commit  # import it (adds only what is new)
```

## Run

```
.venv\Scripts\uvicorn app.main:app --reload
```

API docs: http://127.0.0.1:8000/docs

Everything except `/api/health` and `/api/auth/*` needs a signed-in user (session cookie).
On a fresh database the screens offer a one-time "create admin account" step (only from
this PC). On a shared server, create the admin from the command line instead:

```
.venv\Scripts\python -m app.admin grant <username>         # make admin (asks for a password)
.venv\Scripts\python -m app.admin set-password <username>  # reset a password
.venv\Scripts\python -m app.admin revoke <username>
.venv\Scripts\python -m app.admin list
```

Admin rights can't be granted through the API or the screens.

## Test

```
.venv\Scripts\python -m pytest
```

## Settings

Environment variables (or `backend/.env`):

| Variable | Default | Purpose |
|---|---|---|
| `IPMS_DATABASE_URL` | `sqlite:///./ipms_sep.db` | Database. Change to a Postgres URL when needed. |
| `IPMS_CORP_IP_MODE` | `mock` | Corporate IPMS link. Only `mock` exists today. |
| `IPMS_COOKIE_SECURE` | `false` | Send the sign-in cookie over HTTPS only. Turn on for a shared HTTPS server. |
| `IPMS_ALLOW_SETUP_SCREEN` | `true` | One-time admin setup screen (local only). Turn off on a shared server. |
| `IPMS_PUBLIC_BASE_URL` | empty | Server address; turns claim-chart names in exports into links. |

## Changing the data model

Edit `app/models.py`, then:

```
.venv\Scripts\alembic revision --autogenerate -m "describe the change"
.venv\Scripts\alembic upgrade head
```

## Where things live

| Path | What |
|---|---|
| `app/models.py` | All tables (full traceability chain) |
| `app/reference/releases.py` | The one maintained 3GPP release list |
| `app/corpip/` | Corporate IPMS link: interface, mock, mismatch check |
| `app/rules.py` | Business rules (ETSI declaration needs a candidate SEP) |
| `app/audit.py` | Automatic audit log |
| `app/security.py`, `app/routers/auth.py` | Passwords, sessions, sign-in |
| `app/routers/admin.py`, `app/admin.py` | Admin API; admin command line |
| `app/routers/` | API endpoints |
| `app/ipdbms/` | IP DBMS Excel import (parse, then add-only / flag differences) |
| `app/ipdbms/specs.py` | Specs & clauses sheet: template of all IPs, and its import |
| `app/reference/action_rules.py` | Which IP DBMS tasks are action items, and for whom |
