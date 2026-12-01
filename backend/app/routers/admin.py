"""Admin area: users, roles and permissions, and the full audit log. Admin only."""

from datetime import date, datetime, time, timezone

from fastapi import APIRouter, HTTPException, Query, Response
from sqlalchemy import func, select

from .. import schemas as s
from ..deps import DB, Admin, apply_update, get_or_404
from ..enums import PERMISSION_LABELS, AuditAction, Permission
from ..models import AuditLog, Role, User, utcnow
from ..security import end_all_sessions, set_password

router = APIRouter(prefix="/api/admin", tags=["admin"])

VALID_PERMISSIONS = {p.value for p in Permission}


def _check_permissions(permissions: list[str]) -> list[str]:
    unknown = sorted(set(permissions) - VALID_PERMISSIONS)
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unknown permissions: {', '.join(unknown)}")
    return [p.value for p in Permission if p.value in permissions]  # stable order, no duplicates


def _check_role(db: DB, role_id: int | None) -> None:
    if role_id is not None:
        get_or_404(db, Role, role_id)


def _log(db: DB, admin: User, user: User, field: str, value: str) -> None:
    """Explicit audit entry for actions whose values must not be logged (e.g. passwords)."""
    db.add(AuditLog(timestamp=utcnow(), user_id=admin.id, entity_type="User", entity_id=user.id,
                    action=AuditAction.UPDATE, field=field, new_value=value))


# --- Permissions and roles ---------------------------------------------------------------


@router.get("/permissions", response_model=list[s.PermissionOut])
def list_permissions(_admin: Admin):
    return [s.PermissionOut(key=p.value, label=PERMISSION_LABELS[p]) for p in Permission]


@router.get("/roles", response_model=list[s.RoleOut])
def list_roles(db: DB, _admin: Admin):
    return db.scalars(select(Role).order_by(Role.id)).all()


@router.post("/roles", response_model=s.RoleOut, status_code=201)
def create_role(body: s.RoleIn, db: DB, _admin: Admin):
    role = Role(name=body.name.strip(), description=body.description,
                permissions=_check_permissions(body.permissions), is_builtin=False)
    db.add(role)
    db.commit()
    return role


@router.patch("/roles/{role_id}", response_model=s.RoleOut)
def update_role(role_id: int, body: s.RoleUpdate, db: DB, _admin: Admin):
    role = get_or_404(db, Role, role_id)
    if body.permissions is not None:
        body.permissions = _check_permissions(body.permissions)
    if body.name is not None:
        body.name = body.name.strip()
    apply_update(role, body)
    db.commit()
    return role


@router.delete("/roles/{role_id}", status_code=204)
def delete_role(role_id: int, db: DB, _admin: Admin):
    role = get_or_404(db, Role, role_id)
    if role.is_builtin:
        raise HTTPException(status_code=409, detail="Built-in roles can't be deleted (you can change what they allow).")
    in_use = db.scalar(select(func.count(User.id)).where(User.role_id == role.id))
    if in_use:
        raise HTTPException(status_code=409, detail=f"{in_use} user(s) still have this role. Move them first.")
    db.delete(role)
    db.commit()
    return Response(status_code=204)


# --- Users --------------------------------------------------------------------------------


@router.get("/users", response_model=list[s.AdminUserOut])
def list_users(db: DB, _admin: Admin):
    return db.scalars(select(User).order_by(User.display_name)).all()


@router.post("/users", response_model=s.AdminUserOut, status_code=201)
def create_user(body: s.AdminUserCreate, db: DB, admin: Admin):
    if db.scalar(select(User.id).where(func.lower(User.username) == body.username.lower())):
        raise HTTPException(status_code=409, detail="That username is taken.")
    _check_role(db, body.role_id)
    user = User(username=body.username, display_name=body.display_name.strip(), role_id=body.role_id)
    set_password(user, body.password, must_change=True)  # they choose their own at first sign-in
    db.add(user)
    db.commit()
    return user


@router.patch("/users/{user_id}", response_model=s.AdminUserOut)
def update_user(user_id: int, body: s.AdminUserUpdate, db: DB, admin: Admin):
    user = get_or_404(db, User, user_id)
    if user.id == admin.id and body.is_active is False:
        raise HTTPException(status_code=409, detail="You can't deactivate your own account.")
    if "role_id" in body.model_fields_set:
        _check_role(db, body.role_id)
    apply_update(user, body)
    if body.is_active is False:
        end_all_sessions(db, user)  # signed out immediately
    db.commit()
    return user


@router.post("/users/{user_id}/reset-password", response_model=s.AdminUserOut)
def reset_password(user_id: int, body: s.ResetPasswordIn, db: DB, admin: Admin):
    user = get_or_404(db, User, user_id)
    set_password(user, body.password, must_change=True)
    end_all_sessions(db, user)
    _log(db, admin, user, "password", "reset by admin")
    db.commit()
    return user


# --- Audit log --------------------------------------------------------------------------------


@router.get("/audit", response_model=list[s.AuditOut])
def audit_log(
    db: DB,
    _admin: Admin,
    user_id: int | None = None,
    entity_type: str | None = None,
    entity_id: int | None = None,
    invention_id: int | None = None,
    action: AuditAction | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    before_id: int | None = Query(None, description="For paging: only entries older than this id"),
    limit: int = Query(200, ge=1, le=1000),
):
    stmt = select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)
    if user_id is not None:
        stmt = stmt.where(AuditLog.user_id == user_id)
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if entity_id is not None:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    if invention_id is not None:
        stmt = stmt.where(AuditLog.invention_id == invention_id)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if date_from:
        stmt = stmt.where(AuditLog.timestamp >= datetime.combine(date_from, time.min, tzinfo=timezone.utc))
    if date_to:
        stmt = stmt.where(AuditLog.timestamp <= datetime.combine(date_to, time.max, tzinfo=timezone.utc))
    if before_id is not None:
        stmt = stmt.where(AuditLog.id < before_id)
    return db.scalars(stmt).all()


@router.get("/audit/entity-types", response_model=list[str])
def audit_entity_types(db: DB, _admin: Admin):
    return db.scalars(select(AuditLog.entity_type).distinct().order_by(AuditLog.entity_type)).all()

