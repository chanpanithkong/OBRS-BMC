"""Create the first operator and its administrator on an empty production database (no demo data).

    python -m app.create_operator --name "Mekong Express" --email owner@example.com --full-name "Sok Dara"

The password is generated and shown once. The administrator changes it and turns on 2FA after signing in.
"""

import argparse
import asyncio
import secrets
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal, engine
from app.core.security import hash_password
from app.models import Operator, Staff


async def create_operator(db: AsyncSession, code: str, name: str, email: str, full_name: str) -> str:
    """Add the operator with one SYS account, and return that account's password."""
    code, email = code.strip().upper(), email.strip().lower()
    if not (code and name.strip() and full_name.strip() and "@" in email):
        raise ValueError("Give a code, a name, a full name and a valid email")
    if (await db.execute(select(Operator.id).where(Operator.operator_code == code))).first():
        raise ValueError(f"Operator {code} already exists")
    password = secrets.token_urlsafe(15)
    operator_id = uuid.uuid4()
    db.add(
        Operator(
            id=operator_id,
            tenant_id=operator_id,
            created_by="system:setup",
            operator_code=code,
            display_name=name.strip(),
            sales_enabled=True,
        )
    )
    await db.flush()
    db.add(
        Staff(
            tenant_id=operator_id,
            created_by="system:setup",
            operator_id=operator_id,
            email=email,
            full_name=full_name.strip(),
            role_code="SYS",
            enabled=True,
            password_hash=hash_password(password),
            totp_enabled=False,
        )
    )
    await db.commit()
    return password


async def _main() -> None:
    parser = argparse.ArgumentParser(description="Create an operator and its administrator")
    parser.add_argument("--code", default="PP01", help="Operator code used at sign-in (default: PP01)")
    parser.add_argument("--name", required=True, help="Company name")
    parser.add_argument("--email", required=True, help="Email of the administrator")
    parser.add_argument("--full-name", required=True, help="Name of the administrator")
    args = parser.parse_args()
    try:
        async with AsyncSessionLocal() as db:
            password = await create_operator(db, args.code, args.name, args.email, args.full_name)
    except ValueError as exc:
        raise SystemExit(str(exc))
    finally:
        await engine.dispose()
    print(f"Operator {args.code.strip().upper()} is ready.")
    print(f"Sign in as {args.email.strip().lower()} with this password (shown only once): {password}")


if __name__ == "__main__":
    asyncio.run(_main())
