# IPMS-SEP backend

FastAPI + SQLAlchemy + SQLite (v1). Development uses DUMMY data only.

## First-time setup (Windows, from `backend/`)

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\alembic upgrade head      # create the database tables
.venv\Scripts\python -m app.seed        # optional: load dummy demo data
```

## Run

```
.venv\Scripts\uvicorn app.main:app --reload
```

API docs: http://127.0.0.1:8000/docs

Until real login exists, send an `X-User: <username>` header to act as a user
(default: `dev.user`). Every change is written to the audit log under that user.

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
| `IPMS_DEV_DEFAULT_USER` | `dev.user` | User when no `X-User` header is sent. |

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
| `app/routers/` | API endpoints |
| `app/seed.py` | Dummy demo data |
