"""Safely update only the existing Plant Manager demo identity fields."""
from sqlalchemy import select

from app.database import SessionLocal
from app.models.auth import User
from app.models.org import Branch


USER_CODE = "USR-001"
NEW_NAME = "Samiksha Jagdale"
NEW_EMAIL = "samiksha.jagdale@inventory.example"
BRANCH_CODE = "PLT-01"


def main() -> None:
    with SessionLocal() as db:
        with db.begin():
            user = db.scalar(select(User).where(User.user_code == USER_CODE).with_for_update())
            if user is None:
                raise RuntimeError(f"Expected existing demo user {USER_CODE}; no changes were made")
            if not any(role.name == "Plant Manager" for role in user.roles):
                raise RuntimeError(f"{USER_CODE} is not a Plant Manager; no changes were made")

            duplicate = db.scalar(select(User.id).where(User.email == NEW_EMAIL, User.id != user.id))
            if duplicate is not None:
                raise RuntimeError(f"{NEW_EMAIL} is already assigned to another user; no changes were made")

            branch = db.scalar(select(Branch).where(Branch.branch_code == BRANCH_CODE).with_for_update())
            user.name = NEW_NAME
            user.email = NEW_EMAIL
            if branch is not None:
                branch.manager_name = NEW_NAME

    print(f"Updated {USER_CODE} identity and {BRANCH_CODE} manager label; IDs and relationships were preserved.")


if __name__ == "__main__":
    main()
