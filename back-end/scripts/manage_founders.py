"""CLI helper to update founder usernames/passwords and reset any account password.

Usage (from back-end/):
  PYTHONPATH=. .venv/bin/python scripts/manage_founders.py list
  PYTHONPATH=. .venv/bin/python scripts/manage_founders.py apply-defaults
  PYTHONPATH=. .venv/bin/python scripts/manage_founders.py reset-password JanithaR NewPass123
"""
import asyncio
import sys
from sqlalchemy import func, or_, select
from app.core.database import AsyncSessionLocal
from app.core.security import get_password_hash
from app.modules.auth.models import User, UserRole
import app.modules.accounting.models  # noqa: F401 - register SQLAlchemy relationships
import app.modules.commercial.models  # noqa: F401
import app.modules.founders.models  # noqa: F401
import app.modules.printing_3d.models  # noqa: F401

FOUNDER_UPDATES = [
    {"old_email": "janitha@visioncraft.lk", "full_name": "Janitha", "username": "JanithaR", "password": "Janitha123"},
    {"old_email": "lalitha@visioncraft.lk", "full_name": "Lalitha", "username": "LalithaR", "password": "Lalitha123"},
    {"old_email": "thakshila@visioncraft.lk", "full_name": "Thakshila", "username": "ThakshilaK", "password": "Thakshila123"},
    {"old_email": "melanka@visioncraft.lk", "full_name": "Melanka", "username": "MelankaW", "password": "Melanka123"},
]


async def list_founders() -> None:
    async with AsyncSessionLocal() as session:
        res = await session.execute(
            select(User)
            .where(User.role.in_([UserRole.FOUNDER.value, UserRole.SUPER_ADMIN.value]))
            .order_by(User.full_name)
        )
        users = res.scalars().all()
        if not users:
            print("No founder accounts found.")
            return
        for u in users:
            print(f"- {u.full_name}: username/email={u.email} role={u.role} active={u.is_active}")


async def apply_defaults() -> None:
    async with AsyncSessionLocal() as session:
        for entry in FOUNDER_UPDATES:
            res = await session.execute(
                select(User).where(
                    or_(
                        func.lower(User.email) == entry["old_email"].lower(),
                        func.lower(User.email) == entry["username"].lower(),
                        func.lower(User.full_name) == entry["full_name"].lower(),
                    )
                ).limit(1)
            )
            user = res.scalar_one_or_none()
            if user:
                old = user.email
                user.email = entry["username"]
                user.password_hash = get_password_hash(entry["password"])
                user.is_active = True
                print(f"Updated {entry['full_name']}: {old} -> {user.email}")
            else:
                user = User(
                    email=entry["username"],
                    password_hash=get_password_hash(entry["password"]),
                    full_name=entry["full_name"],
                    role=UserRole.FOUNDER.value,
                    is_active=True,
                )
                session.add(user)
                print(f"Created {entry['full_name']}: {user.email}")
        await session.commit()
    print("Done.")


async def reset_password(identifier: str, new_password: str) -> None:
    if len(new_password) < 6:
        raise SystemExit("Error: new password must be at least 6 characters long.")
    async with AsyncSessionLocal() as session:
        res = await session.execute(
            select(User).where(func.lower(User.email) == identifier.strip().lower())
        )
        user = res.scalar_one_or_none()
        if not user:
            raise SystemExit(f"Error: no user found matching '{identifier}'.")
        user.password_hash = get_password_hash(new_password)
        await session.commit()
        print(f"Password reset successfully for {user.full_name} ({user.email}).")


def main() -> None:
    args = sys.argv[1:]
    if not args or args[0] == "list":
        asyncio.run(list_founders())
    elif args[0] == "apply-defaults":
        asyncio.run(apply_defaults())
    elif args[0] == "reset-password" and len(args) == 3:
        asyncio.run(reset_password(args[1], args[2]))
    else:
        print(__doc__)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
