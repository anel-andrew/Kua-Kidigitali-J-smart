"""Create the first super admin (registration only creates learners).

    python scripts/create_admin.py --name "Jina Lako" --email admin@example.com

The password is read from a hidden prompt (or KK_ADMIN_PASSWORD for automation) and never
printed. Uses DATABASE_URL from the environment / .env. Refuses if the email already exists.
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import os
import sys

from sqlalchemy import select

from app.core.config import get_settings
from app.core.permissions import UserRole
from app.core.security import hash_password
from app.database import models as _models  # noqa: F401  (registers every model)
from app.database.session import get_session_factory
from app.modules.auth.models import User


def read_password() -> str:
    password = os.environ.get("KK_ADMIN_PASSWORD")
    if password:
        return password
    first = getpass.getpass("Password (min 8 characters): ")
    if first != getpass.getpass("Repeat password: "):
        sys.exit("Passwords do not match.")
    return first


async def create(name: str, email: str, password: str) -> None:
    get_settings()  # validates configuration before touching the database
    async with get_session_factory()() as session:
        email = email.strip().lower()
        if await session.scalar(select(User.id).where(User.email == email)):
            sys.exit("A user with this email already exists.")
        session.add(
            User(
                name=name.strip(),
                email=email,
                password_hash=hash_password(password),
                role=UserRole.SUPER_ADMIN,
                active=True,
                interests=[],
            )
        )
        await session.commit()
    print(f"Super admin {email} created.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--name", required=True)
    parser.add_argument("--email", required=True)
    args = parser.parse_args()
    password = read_password()
    if not 8 <= len(password) <= 128:
        sys.exit("Use 8 to 128 characters (the same rule as the API).")
    # psycopg async cannot use the Windows ProactorEventLoop.
    asyncio.run(create(args.name, args.email, password), loop_factory=asyncio.SelectorEventLoop)


if __name__ == "__main__":
    main()
