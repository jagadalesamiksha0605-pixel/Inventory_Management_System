"""
RBAC audit fix migration.
- Adds the missing `master.write` permission used by Material Master endpoints.
- Grants the `*.write` umbrella permissions that backend endpoints require
  (inward.write, issue.write, production.write, dispatch.write, warehouse.write,
  procurement.write) to the roles that already hold the matching granular
  create/edit permissions.
- Creates users for Branch Manager, Finance Officer and Procurement Officer
  roles so every role can be exercised independently.
Idempotent: safe to run multiple times.
"""
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app.config import settings
from app.core.security import hash_password
from app.models.auth import Permission, Role, RolePermission, User, UserRole
from app.models.org import Branch


def _perm_id(db: Session, code: str) -> int:
    p = db.scalar(select(Permission).where(Permission.code == code))
    if not p:
        p = Permission(code=code, module="Master", action="write", description="Manage material master and category data")
        db.add(p)
        db.flush()
    return p.id


def _grant(db: Session, role_code: str, perm_code: str):
    role = db.scalar(select(Role).where(Role.role_code == role_code))
    perm = db.scalar(select(Permission).where(Permission.code == perm_code))
    if not role or not perm:
        print(f"  ! skip {role_code}/{perm_code} (missing)")
        return
    exists = db.scalar(
        select(RolePermission).where(RolePermission.role_id == role.id, RolePermission.permission_id == perm.id)
    )
    if not exists:
        db.add(RolePermission(role_id=role.id, permission_id=perm.id))
        print(f"  + {role_code} += {perm_code}")


def _ensure_user(db: Session, user_code: str, name: str, email: str, role_code: str, branch_code: str):
    user = db.scalar(select(User).where(User.email == email))
    if user:
        # ensure role assignment exists
        role = db.scalar(select(Role).where(Role.role_code == role_code))
        ur = db.scalar(select(UserRole).where(UserRole.user_id == user.id, UserRole.role_id == role.id))
        if not ur:
            db.add(UserRole(user_id=user.id, role_id=role.id))
            print(f"  + linked {email} -> {role_code}")
        return
    br = db.scalar(select(Branch).where(Branch.branch_code == branch_code))
    role = db.scalar(select(Role).where(Role.role_code == role_code))
    pw = hash_password("inventory123")
    u = User(user_code=user_code, name=name, email=email, password_hash=pw,
             default_branch_id=br.id if br else None, status="Active")
    db.add(u)
    db.flush()
    db.add(UserRole(user_id=u.id, role_id=role.id))
    print(f"  + created user {email} ({role_code}, branch {branch_code})")


def main():
    engine = create_engine(settings.database_url)
    with Session(engine) as db:
        # 1. Ensure master.write permission exists
        _perm_id(db, "master.write")
        print("master.write permission ensured")

        # 2. Grant write permissions to roles holding the matching granular perms
        grants = {
            "ROLE-02": ["inward.write", "issue.write", "dispatch.write", "warehouse.write"],  # Store Keeper
            "ROLE-04": ["master.write", "procurement.write", "inward.write", "issue.write",
                        "production.write", "dispatch.write", "warehouse.write"],              # Branch Manager
            "ROLE-06": ["procurement.write"],                                                  # Procurement Officer
        }
        for role_code, perms in grants.items():
            for p in perms:
                _grant(db, role_code, p)

        # 3. Users for every role (password: inventory123)
        _ensure_user(db, "USR-004", "Arjun Rao", "arjun.rao@inventory.example", "ROLE-04", "PLT-02")
        _ensure_user(db, "USR-005", "Nisha Kapoor", "nisha.kapoor@inventory.example", "ROLE-05", "PLT-01")
        _ensure_user(db, "USR-006", "Kabir Shah", "kabir.shah@inventory.example", "ROLE-06", "PLT-01")

        db.commit()
        print("RBAC fix migration complete.")


if __name__ == "__main__":
    main()
