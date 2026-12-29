"""
Enhanced security module for Inventory Management System RBAC system.
Handles authentication, authorization, session management, and access control.
"""
import hashlib
from datetime import datetime, timedelta, timezone
from typing import Optional
import jwt
import hashlib
from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from sqlalchemy import select, and_
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models.auth import User, Role, Permission, UserRole, RolePermission
from ..models.audit import UserSession
from ..models.org import Branch

password_hash = PasswordHash.recommended()
bearer_scheme = HTTPBearer(auto_error=False)


class AccessDeniedException(HTTPException):
    """Custom exception for access denied scenarios with detailed information."""
    
    def __init__(
        self,
        detail: str,
        required_permission: Optional[str] = None,
        module: Optional[str] = None,
        action: Optional[str] = None,
        reason: str = "permission",
        status_code: int = status.HTTP_403_FORBIDDEN,
    ):
        super().__init__(status_code=status_code, detail={
            "type": "access_denied",
            "message": detail,
            "required_permission": required_permission,
            "module": module,
            "action": action,
            "reason": reason,
            "suggestion": "Contact your system administrator to request access"
        })


def hash_password(plain: str) -> str:
    """Hash a password using pwdlib."""
    return password_hash.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    """Verify a password against its hash."""
    return password_hash.verify(plain, hashed)


def create_access_token(user_id: int, email: str, permissions: list[str], branch_access: dict) -> str:
    """Create a JWT access token with user information."""
    exp = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    payload = {
        "sub": str(user_id),
        "email": email,
        "permissions": permissions,
        "branch_access": branch_access,
        "exp": exp,
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict:
    """Decode and validate a JWT token."""
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token has expired")
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token") from exc


def get_current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """
    Resolve authenticated user via Bearer token.
    NO FALLBACK - requires valid authentication.
    """
    if not creds or not creds.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please login."
        )
    
    try:
        payload = decode_token(creds.credentials)
        user_id = int(payload["sub"])
        user = db.get(User, user_id)
        
        if not user:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
        
        if user.status != "Active":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User account is inactive")

        # Verify the session backing this token is still active and unexpired
        token_hash = hashlib.sha256(creds.credentials.encode()).hexdigest()
        session = db.scalar(
            select(UserSession).where(
                and_(
                    UserSession.user_id == user.id,
                    UserSession.token_hash == token_hash,
                    UserSession.is_active == True,
                )
            )
        )
        if not session:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session expired or revoked. Please login again.",
            )
        expires_at = session.expires_at
        if expires_at is not None and expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at is not None and expires_at <= datetime.now(timezone.utc):
            session.is_active = False
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session expired. Please login again.",
            )
        session.last_activity = datetime.now(timezone.utc)
        db.commit()

        # Enforce branch-level access for ?branch=/?branch_code= query filters.
        # Runs inside the request's DB session so it respects the caller's branch scope.
        branch_code = request.query_params.get("branch") or request.query_params.get("branch_code")
        if branch_code and branch_code != "ALL":
            br = db.scalar(select(Branch).where(Branch.branch_code == branch_code))
            if not br:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Branch not found")
            if not has_branch_access(user, br.id):
                access = user_branch_access(user)
                allowed = []
                if not access["all_branches"]:
                    for bid in access["allowed_branches"]:
                        b = db.get(Branch, bid)
                        if b:
                            allowed.append(b.branch_code)
                raise AccessDeniedException(
                    detail=f"You are not authorized to access branch {branch_code}. Your account is assigned to "
                           f"{'all branches' if access['all_branches'] else ', '.join(allowed) if allowed else 'no branches'}.",
                    reason="branch_restriction",
                    module="Branch",
                    action="access",
                )

        # Store user info in request state for audit logging
        request.state.user_id = user.id
        request.state.user_email = user.email
        
        return user
        
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token format") from exc


def user_permissions(user: User) -> set[str]:
    """Get all permissions for a user through their roles."""
    perms: set[str] = set()
    for role in user.roles:
        for perm in role.permissions:
            perms.add(perm.code)
    return perms


def user_branch_access(user: User) -> dict:
    """Get branch access information for a user."""
    # Check if user has wildcard permission (Plant Manager)
    perms = user_permissions(user)
    if "*" in perms:
        return {"all_branches": True, "allowed_branches": []}
    
    # Check role branch scope
    for role in user.roles:
        if role.branch_scope == "all":
            return {"all_branches": True, "allowed_branches": []}
        elif role.branch_scope == "assigned":
            # User restricted to their default branch
            if user.default_branch_id:
                branch = user.default_branch_id
                return {"all_branches": False, "allowed_branches": [branch]}
            else:
                return {"all_branches": False, "allowed_branches": []}
    
    # Default: no branch access
    return {"all_branches": False, "allowed_branches": []}


def has_permission(user: User, perm_code: str) -> bool:
    """Check if user has a specific permission."""
    perms = user_permissions(user)
    return "*" in perms or perm_code in perms


def has_branch_access(user: User, branch_id: int) -> bool:
    """Check if user has access to a specific branch."""
    branch_access = user_branch_access(user)

    if branch_access["all_branches"]:
        return True

    return branch_id in branch_access["allowed_branches"]


def allowed_branch_ids(user: User) -> list[int] | None:
    """Return list of allowed branch ids, or None when the user may access all branches."""
    access = user_branch_access(user)
    if access["all_branches"]:
        return None
    return list(access["allowed_branches"])


def resolve_scoped_branch(db: Session, user: User, requested: str | None) -> str | None:
    """Return the effective branch code for list endpoints.

    Branch-restricted users with no explicit ?branch= are scoped to their first
    allowed branch so they cannot read other branches' data. An explicit request
    for a disallowed branch is left untouched (middleware/endpoint checks reject it).
    """
    access = user_branch_access(user)
    if access["all_branches"] or not access["allowed_branches"]:
        return requested
    if requested:
        return requested
    first = db.get(Branch, access["allowed_branches"][0])
    return first.branch_code if first else requested


def require_permission(perm_code: str, module: str = None, action: str = None):
    """
    Dependency for enforcing backend RBAC permission checks.
    Returns detailed access denied information.
    """
    def checker(user: User = Depends(get_current_user)) -> User:
        perms = user_permissions(user)
        
        # Check wildcard permission
        if "*" in perms:
            return user
        
        # Check specific permission
        if perm_code in perms:
            return user
        
        # Determine permission details for error message
        perm_info = None
        for role in user.roles:
            for perm in role.permissions:
                if perm.code == perm_code:
                    perm_info = perm
                    break
            if perm_info:
                break
        
        module_name = module or (perm_info.module if perm_info else "Unknown")
        action_name = action or (perm_info.action if perm_info else "access")
        
        # Determine denial reason
        user_roles = [r.name for r in user.roles]
        if not user_roles:
            reason = "no_role"
        elif "*" not in perms and perm_code not in perms:
            reason = "missing_permission"
        else:
            reason = "role_restriction"
        
        raise AccessDeniedException(
            detail=f"You don't have permission to {action_name.lower()} {module_name.lower()}",
            required_permission=perm_code,
            module=module_name,
            action=action_name,
            reason=reason,
        )
    
    return checker


def require_branch_access(branch_param: str = "branch"):
    """
    Dependency for enforcing branch-level access control.
    """
    def checker(
        request: Request,
        user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        # Get branch from query params or request state
        branch_code = request.query_params.get(branch_param)
        
        if not branch_code:
            # No branch specified, allow access (will be filtered later)
            return user
        
        # Get branch by code
        branch = db.scalar(select(Branch).where(Branch.branch_code == branch_code))
        if not branch:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Branch not found")
        
        # Check branch access
        if not has_branch_access(user, branch.id):
            user_branch_access_info = user_branch_access(user)
            allowed_branches = []
            
            if not user_branch_access_info["all_branches"]:
                for branch_id in user_branch_access_info["allowed_branches"]:
                    b = db.get(Branch, branch_id)
                    if b:
                        allowed_branches.append(b.branch_code)
            
            raise AccessDeniedException(
                detail=f"You are not authorized to access branch {branch_code}. Your account is assigned to {'all branches' if user_branch_access_info['all_branches'] else ', '.join(allowed_branches) if allowed_branches else 'no branches'}.",
                reason="branch_restriction",
                module="Branch",
                action="access",
            )
        
        return user
    
    return checker


def assert_branch_access(db: Session, user: User, branch_id: int | None):
    """Raise AccessDeniedException if the user may not access the given branch."""
    if branch_id is None:
        return
    if has_branch_access(user, branch_id):
        return
    br = db.get(Branch, branch_id)
    branch_code = br.branch_code if br else str(branch_id)
    access = user_branch_access(user)
    allowed = []
    if not access["all_branches"]:
        for bid in access["allowed_branches"]:
            b = db.get(Branch, bid)
            if b:
                allowed.append(b.branch_code)
    raise AccessDeniedException(
        detail=f"You are not authorized to access branch {branch_code}. Your account is assigned to "
               f"{'all branches' if access['all_branches'] else ', '.join(allowed) if allowed else 'no branches'}.",
        reason="branch_restriction",
        module="Branch",
        action="access",
    )


def require_any_permission(perm_codes: list[str], module: str = None, action: str = None):
    """
    Dependency for requiring any of multiple permissions.
    """
    def checker(user: User = Depends(get_current_user)) -> User:
        perms = user_permissions(user)
        
        # Check wildcard permission
        if "*" in perms:
            return user
        
        # Check if user has any of the required permissions
        for perm_code in perm_codes:
            if perm_code in perms:
                return user
        
        # Determine denial reason
        user_roles = [r.name for r in user.roles]
        if not user_roles:
            reason = "no_role"
        else:
            reason = "missing_permission"
        
        raise AccessDeniedException(
            detail=f"You don't have permission to {action or 'access'} {module or 'this resource'}",
            required_permission=perm_codes[0] if perm_codes else None,
            module=module,
            action=action,
            reason=reason,
        )
    
    return checker


def log_access_denied(
    db: Session,
    user: User,
    attempted_module: str,
    attempted_action: str,
    required_permission: str,
    denial_reason: str,
    request: Request,
):
    """Log access denied attempts for security monitoring."""
    from ..models.audit import AccessDeniedLog
    
    log = AccessDeniedLog(
        user_id=user.id,
        attempted_module=attempted_module,
        attempted_action=attempted_action,
        required_permission=required_permission,
        denial_reason=denial_reason,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    db.add(log)
    db.commit()


def audit_log(
    db: Session,
    user: User,
    action: str,
    module: str,
    entity_type: str = None,
    entity_id: str = None,
    old_values: dict = None,
    new_values: dict = None,
    request: Request = None,
):
    """Log user actions for audit trail."""
    from ..models.audit import AuditLog
    
    log = AuditLog(
        user_id=user.id if user else None,
        action=action,
        module=module,
        entity_type=entity_type,
        entity_id=entity_id,
        old_values=old_values,
        new_values=new_values,
        ip_address=request.client.host if request and request.client else None,
        user_agent=request.headers.get("user-agent") if request else None,
    )
    db.add(log)
    db.commit()
