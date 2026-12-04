from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, OperationalError

from . import audit  # noqa: F401  (registers the audit log hook)
from .config import get_settings
from .db import SessionLocal
from .local_users import sync_local_users
from .security import sync_roles
from .reference.releases import sync_releases
from .routers import admin, attachments, auth, export, inventions, ipdbms, reference, standards
from .rules import RuleViolation
from .ui import mount_ui


@asynccontextmanager
async def lifespan(_app: FastAPI):
    with SessionLocal() as db:
        try:
            sync_releases(db)
            sync_roles(db)
            sync_local_users(db)
        except OperationalError as exc:
            raise RuntimeError("Database is not set up. From backend/, run: alembic upgrade head") from exc
    yield


app = FastAPI(title="IPMS-SEP", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RuleViolation)
async def _rule_violation(_request: Request, exc: RuleViolation):
    return JSONResponse(status_code=409, content={"detail": exc.message})


@app.exception_handler(IntegrityError)
async def _integrity_error(_request: Request, _exc: IntegrityError):
    return JSONResponse(
        status_code=409,
        content={"detail": "Conflicts with existing data (duplicate number or unknown linked record)."},
    )


app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(reference.router)
app.include_router(inventions.router)
app.include_router(standards.router)
app.include_router(attachments.router)
app.include_router(export.router)
app.include_router(ipdbms.router)

# Must come last: it answers every path the API doesn't.
mount_ui(app)
