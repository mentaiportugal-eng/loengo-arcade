"""Cria (ou promove) um administrador. Para o arranque de um ambiente de produção.

Uso (no servidor):
  docker compose run --rm api python -m scripts.create_admin --email ops@loengo.ao --name "Ops"
A palavra-passe é pedida no terminal (ou lida de LOENGO_ADMIN_PASSWORD, para automação).
"""

import argparse
import asyncio
import getpass
import os
import sys

from sqlalchemy import func, select

from app.core.security import hash_password
from app.db.enums import UserRole
from app.db.models import User
from app.db.session import get_engine, get_sessionmaker
from app.modules.auth.service import normalize_email

MIN_PASSWORD = 12


async def create_admin(email: str, name: str, password: str | None) -> str:
    email = normalize_email(email)
    async with get_sessionmaker()() as session:
        user = await session.scalar(select(User).where(func.lower(User.email) == email))
        if user is not None:
            user.role = UserRole.ADMIN
            if password:
                user.password_hash = hash_password(password)
            await session.commit()
            return f"promoted existing user {email} to admin"
        if not password:
            raise SystemExit("a password is required to create a new user")
        session.add(
            User(
                email=email,
                display_name=name,
                password_hash=hash_password(password),
                role=UserRole.ADMIN,
            )
        )
        await session.commit()
        return f"created admin {email}"


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", default="Administrador")
    parser.add_argument(
        "--keep-password", action="store_true", help="só promover, sem mudar a password"
    )
    args = parser.parse_args()

    password: str | None = None
    if not args.keep_password:
        password = os.environ.get("LOENGO_ADMIN_PASSWORD") or getpass.getpass("Palavra-passe: ")
        if len(password) < MIN_PASSWORD:
            sys.exit(f"password must have at least {MIN_PASSWORD} characters")

    async def run() -> None:
        try:
            print(await create_admin(args.email, args.name, password))
        finally:
            await get_engine().dispose()

    asyncio.run(run())


if __name__ == "__main__":
    main()
