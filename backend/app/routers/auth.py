"""
Enhanced authentication router for Inventory Management System RBAC system.
Handles login, logout, user management, and session management.
"""
import hashlib
import ipaddress
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select, and_
from sqlalchemy.orm import Session

from ..core.security import (
    create_access_token, decode_token, get_current_user, hash_password, verify_password,
    require_permission, user_permissions, user_branch_access, has_branch_access,
    audit_log, AccessDeniedException
)
from ..core.transactions import next_code
from ..core.delegation import direct_po_authority
from ..config import settings
from ..database import get_db
from ..models.auth import Role, User, UserRole, Permission
from ..models.audit import UserSession, AuditLog, AccessDeniedLog
from ..models.commercial import SystemSetting
from ..models.org import Branch, StorageZone, Warehouse

router = APIRouter(tags=["Auth & Admin"])


class LoginReq(BaseModel):
    email: str
    password: str


@router.post("/api/auth/demo-session")
def create_local_demo_session(request: Request, db: Session = Depends(get_db)):
    """Issue a normal Plant Manager session for explicitly enabled local demos only."""
    client_host = request.client.host if request.client else ""
    try:
        is_loopback = ipaddress.ip_address(client_host).is_loopback
    except ValueError:
        is_loopback = False
    if not settings.portfolio_demo_enabled or settings.environment.lower() != "development" or not is_loopback:
        raise HTTPException(status_code=404, detail="Local demo access is not enabled")

    user = db.scalar(select(User).where(User.user_code == "USR-001"))
    if not user or user.status != "Active" or not any(role.name == "Plant Manager" for role in user.roles):
        raise HTTPException(status_code=503, detail="The Plant Manager demo user is not available")

    permissions = sorted(user_permissions(user))
    branch_access = user_branch_access(user)
    token = create_access_token(user.id, user.email, permissions, branch_access)
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    session = UserSession(
        user_id=user.id,
        token_hash=hashlib.sha256(token.encode()).hexdigest(),
        expires_at=expires_at,
        ip_address=client_host,
        user_agent=request.headers.get("user-agent"),
        is_active=True,
    )
    db.add(session)
    audit_log(db, user, "demo_session_start", "Auth", request=request)
    db.commit()
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": _serialize_user(user, db),
        "session_id": session.id,
    }


class UserCreate(BaseModel):
    user_code: str | None = None
    name: str = Field(min_length=1)
    email: str = Field(min_length=3)
    password: str = "inventory123"
    role: str
    plant: str
    status: str = "Active"
    branch_restriction: dict | None = None


class RoleCreate(BaseModel):
    role_code: str | None = None
    name: str = Field(min_length=1)
    description: str | None = None
    branch_scope: str = "all"  # 'all', 'assigned', 'none'


class BranchCreate(BaseModel):
    branch_code: str | None = None
    name: str = Field(min_length=1)
    location: str = Field(min_length=1)
    address: str | None = None
    manager_name: str | None = None
    status: str = "Active"


def _serialize_user(u: User, db: Session) -> dict:
    """Serialize user with roles, permissions, and branch access."""
    br = db.get(Branch, u.default_branch_id) if u.default_branch_id else None
    branch_access = user_branch_access(u)
    
    # Get allowed branch codes
    allowed_branches = []
    if not branch_access["all_branches"]:
        for branch_id in branch_access["allowed_branches"]:
            b = db.get(Branch, branch_id)
            if b:
                allowed_branches.append(b.branch_code)
    
    return {
        "id": u.user_code,
        "db_id": u.id,
        "name": u.name,
        "email": u.email,
        "role": u.roles[0].name if u.roles else "Operator",
        "roles": [r.name for r in u.roles],
        "plant": br.name if br else "Manufacturing Plant 01",
        "branch_code": br.branch_code if br else "PLT-01",
        "status": u.status,
        "permissions": sorted(user_permissions(u)),
        "branch_access": {
            "all_branches": branch_access["all_branches"],
            "allowed_branches": allowed_branches,
        },
        "direct_po": direct_po_authority(db, u),
    }


@router.post("/api/auth/login")
def login(payload: LoginReq, request: Request, db: Session = Depends(get_db)):
    """Authenticate user and return JWT token with session tracking."""
    user = db.scalar(select(User).where(User.email == payload.email))
    
    if not user or not verify_password(payload.password, user.password_hash):
        # Log failed login attempt
        audit_log(
            db, user, "login_failed", "Auth", 
            entity_type="User", entity_id=user.user_code if user else payload.email,
            request=request
        )
        raise HTTPException(status_code=401, detail="Invalid email or password")
    
    if user.status != "Active":
        raise HTTPException(status_code=403, detail="User account is inactive")
    
    # Get user permissions and branch access
    permissions = sorted(user_permissions(user))
    branch_access = user_branch_access(user)
    
    # Create JWT token
    token = create_access_token(user.id, user.email, permissions, branch_access)
    
    # Create session record
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    
    session = UserSession(
        user_id=user.id,
        token_hash=token_hash,
        expires_at=expires_at,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        is_active=True,
    )
    db.add(session)
    
    # Log successful login
    audit_log(db, user, "login", "Auth", request=request)
    
    db.commit()
    
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": _serialize_user(user, db),
        "session_id": session.id,
    }


@router.post("/api/auth/logout")
def logout(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Logout user and invalidate session."""
    # Get token from request
    auth_header = request.headers.get("authorization")
    if auth_header and auth_header.startswith("Bearer "):
        token = auth_header.split(" ")[1]
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        
        # Find and deactivate session
        session = db.scalar(
            select(UserSession).where(
                and_(
                    UserSession.user_id == user.id,
                    UserSession.token_hash == token_hash,
                    UserSession.is_active == True
                )
            )
        )
        
        if session:
            session.is_active = False
            session.last_activity = datetime.now(timezone.utc)
            db.commit()
    
    # Log logout
    audit_log(db, user, "logout", "Auth", request=request)
    
    return {"message": "Logged out successfully"}


@router.get("/api/auth/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Get current user information."""
    return _serialize_user(user, db)


@router.get("/api/auth/sessions")
def list_sessions(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """List active sessions for current user."""
    sessions = db.scalars(
        select(UserSession).where(
            and_(
                UserSession.user_id == user.id,
                UserSession.is_active == True,
                UserSession.expires_at > datetime.now(timezone.utc)
            )
        ).order_by(UserSession.last_activity.desc())
    ).all()
    
    return [
        {
            "id": s.id,
            "created_at": s.created_at.isoformat(),
            "expires_at": s.expires_at.isoformat(),
            "last_activity": s.last_activity.isoformat(),
            "ip_address": s.ip_address,
            "user_agent": s.user_agent,
        }
        for s in sessions
    ]


@router.delete("/api/auth/sessions/{session_id}")
def revoke_session(
    session_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Revoke a specific session."""
    session = db.get(UserSession, session_id)
    
    if not session or session.user_id != user.id:
        raise HTTPException(status_code=404, detail="Session not found")
    
    session.is_active = False
    db.commit()
    
    audit_log(db, user, "session_revoked", "Auth", entity_type="Session", entity_id=str(session_id))
    
    return {"message": "Session revoked successfully"}


@router.get("/api/admin/users")
def list_users(db: Session = Depends(get_db), _: User = Depends(require_permission("admin.read"))):
    """List all users (admin only)."""
    users = db.scalars(select(User).order_by(User.id.asc())).all()
    return [_serialize_user(u, db) for u in users]


@router.post("/api/admin/users")
def create_user(
    payload: UserCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("admin.manage")),
):
    """Create a new user (admin only)."""
    if db.scalar(select(User).where(User.email == payload.email)):
        raise HTTPException(status_code=400, detail="Email already registered")
    
    role = db.scalar(select(Role).where(Role.name == payload.role))
    if not role:
        raise HTTPException(status_code=400, detail="Unknown role")
    
    branch = db.scalar(select(Branch).where(Branch.name == payload.plant))
    code = payload.user_code or next_code(db, User, User.user_code, "USR-", 3)
    
    user = User(
        user_code=code,
        name=payload.name,
        email=payload.email,
        password_hash=hash_password(payload.password),
        default_branch_id=branch.id if branch else None,
        branch_restriction=payload.branch_restriction or {},
        status=payload.status,
    )
    db.add(user)
    db.flush()
    db.add(UserRole(user_id=user.id, role_id=role.id))
    
    # Log user creation
    audit_log(
        db, current_user, "user_created", "Admin",
        entity_type="User", entity_id=user.user_code,
        new_values={"name": user.name, "email": user.email, "role": payload.role},
        request=request
    )
    
    db.commit()
    db.refresh(user)
    return _serialize_user(user, db)


@router.put("/api/admin/users/{user_code}")
def update_user(
    user_code: str,
    payload: UserCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("admin.manage")),
):
    """Update a user (admin only)."""
    user = db.scalar(select(User).where(User.user_code == user_code))
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    role = db.scalar(select(Role).where(Role.name == payload.role))
    branch = db.scalar(select(Branch).where(Branch.name == payload.plant))
    
    old_values = {
        "name": user.name,
        "email": user.email,
        "status": user.status,
        "role": user.roles[0].name if user.roles else None,
    }
    
    user.name = payload.name
    user.email = payload.email
    user.status = payload.status
    user.branch_restriction = payload.branch_restriction or {}
    
    if branch:
        user.default_branch_id = branch.id
    
    if role:
        db.query(UserRole).filter(UserRole.user_id == user.id).delete()
        db.add(UserRole(user_id=user.id, role_id=role.id))
    
    # Log user update
    audit_log(
        db, current_user, "user_updated", "Admin",
        entity_type="User", entity_id=user.user_code,
        old_values=old_values,
        new_values={"name": user.name, "email": user.email, "status": user.status, "role": payload.role},
        request=request
    )
    
    db.commit()
    db.refresh(user)
    return _serialize_user(user, db)


@router.get("/api/admin/roles")
def list_roles(db: Session = Depends(get_db), _: User = Depends(require_permission("admin.read"))):
    """List all roles (admin only)."""
    roles = db.scalars(select(Role).order_by(Role.id.asc())).all()
    return [
        {
            "id": r.role_code,
            "name": r.name,
            "permissions": ", ".join(p.code for p in r.permissions) or "Standard",
            "description": r.description or "",
            "branch_scope": r.branch_scope,
        }
        for r in roles
    ]


@router.post("/api/admin/roles")
def create_role(
    payload: RoleCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("admin.manage")),
):
    """Create a new role (admin only)."""
    if db.scalar(select(Role).where(Role.name == payload.name)):
        raise HTTPException(status_code=400, detail="Role already exists")
    
    code = payload.role_code or next_code(db, Role, Role.role_code, "ROLE-", 2)
    r = Role(role_code=code, name=payload.name, description=payload.description, branch_scope=payload.branch_scope)
    db.add(r)
    
    # Log role creation
    audit_log(
        db, current_user, "role_created", "Admin",
        entity_type="Role", entity_id=r.role_code,
        new_values={"name": r.name, "description": r.description, "branch_scope": r.branch_scope},
        request=request
    )
    
    db.commit()
    return {"id": r.role_code, "name": r.name, "permissions": "Custom", "description": r.description or "", "branch_scope": r.branch_scope}


@router.get("/api/branches")
def list_branches(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """List branches visible to the current user."""
    branches = db.scalars(select(Branch).order_by(Branch.id.asc())).all()
    access = user_branch_access(user)
    if not access["all_branches"]:
        allowed = set(access["allowed_branches"])
        branches = [b for b in branches if b.id in allowed]
    return [
        {
            "id": b.branch_code,
            "db_id": b.id,
            "name": b.name,
            "location": b.city,
            "address": b.address or "",
            "manager": b.manager_name or "",
            "status": b.status,
            "is_default": b.is_default,
        }
        for b in branches
    ]


@router.post("/api/branches")
def create_branch(
    payload: BranchCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("admin.manage")),
):
    """Create a new branch (admin only)."""
    if db.scalar(select(Branch).where(Branch.name == payload.name)):
        raise HTTPException(status_code=400, detail="Branch name already exists")
    
    code = payload.branch_code or next_code(db, Branch, Branch.branch_code, "PLT-", 2)
    br = Branch(
        branch_code=code,
        name=payload.name,
        city=payload.location,
        address=payload.address,
        manager_name=payload.manager_name,
        status=payload.status,
        is_default=False,
    )
    db.add(br)
    db.flush()
    
    # Auto-provision default warehouse & 6 standard zones
    wh_code = next_code(db, Warehouse, Warehouse.warehouse_code, "WH-", 2)
    wh = Warehouse(
        warehouse_code=wh_code,
        branch_id=br.id,
        name=f"{br.name} Central Store",
        manager_name=payload.manager_name or "Branch Store Keeper",
        capacity=100000,
        is_default=True,
        status="Active",
    )
    db.add(wh)
    db.flush()
    
    for zc, zn, zt in [
        ("Z-RM", "Raw Material Storage", "RAW_MATERIAL"),
        ("Z-SP", "Spare Parts Storage", "SPARE_PARTS"),
        ("Z-FG", "Finished Goods Storage", "FINISHED_GOODS"),
        ("Z-QH", "QC Hold Area", "QC_HOLD"),
        ("Z-RJ", "Rejected Material Area", "REJECTED"),
        ("Z-DP", "Dispatch Area", "DISPATCH"),
    ]:
        db.add(StorageZone(warehouse_id=wh.id, zone_code=zc, name=zn, zone_type=zt))
    
    # Log branch creation
    audit_log(
        db, current_user, "branch_created", "Admin",
        entity_type="Branch", entity_id=br.branch_code,
        new_values={"name": br.name, "location": br.city},
        request=request
    )
    
    db.commit()
    return {"id": br.branch_code, "db_id": br.id, "name": br.name, "location": br.city, "status": br.status}


@router.put("/api/branches/{branch_code}")
def update_branch(
    branch_code: str,
    payload: BranchCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("admin.manage")),
):
    """Update a branch (admin only)."""
    br = db.scalar(select(Branch).where(Branch.branch_code == branch_code))
    if not br:
        raise HTTPException(status_code=404, detail="Branch not found")
    
    old_values = {"name": br.name, "city": br.city, "status": br.status}
    
    br.name = payload.name
    br.city = payload.location
    br.address = payload.address
    br.manager_name = payload.manager_name
    br.status = payload.status
    
    # Log branch update
    audit_log(
        db, current_user, "branch_updated", "Admin",
        entity_type="Branch", entity_id=br.branch_code,
        old_values=old_values,
        new_values={"name": br.name, "city": br.city, "status": br.status},
        request=request
    )
    
    db.commit()
    return {"id": br.branch_code, "db_id": br.id, "name": br.name, "location": br.city, "status": br.status}


@router.get("/api/admin/settings")
def get_settings(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Get system settings."""
    rows = db.scalars(select(SystemSetting)).all()
    d = {r.key: r.value for r in rows}
    return {
        "company": d.get("company", "Apex Industrial Works"),
        "currency": d.get("currency", "INR (₹)"),
        "lowStockPct": int(d.get("lowStockPct", "100")),
        "dateFormat": d.get("dateFormat", "DD MMM YYYY"),
    }


@router.put("/api/admin/settings")
def update_settings(
    payload: dict,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("admin.manage")),
):
    """Update system settings (admin only)."""
    for k in ("company", "currency", "lowStockPct", "dateFormat"):
        if k in payload:
            row = db.get(SystemSetting, k)
            if row:
                row.value = str(payload[k])
                row.updated_at = datetime.now(timezone.utc)
            else:
                db.add(SystemSetting(key=k, value=str(payload[k])))
    
    # Log settings update
    audit_log(db, current_user, "settings_updated", "Admin", new_values=payload, request=request)
    
    db.commit()
    return get_settings(db)
