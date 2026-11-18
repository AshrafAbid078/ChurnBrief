"""Seed default analyst and manager accounts from environment configuration."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sqlalchemy import select

REPO_ROOT = Path(__file__).resolve().parents[1]
API_DIR = REPO_ROOT / "apps" / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from app.core.config import Settings, get_settings  # noqa: E402
from app.core.db import init_db  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.modules.auth.models import User, UserRole  # noqa: E402

INSECURE_DEFAULT_PASSWORDS = frozenset(
    {
        "",
        "change-me-analyst-password",
        "change-me-manager-password",
    }
)


def seed_users(settings: Settings | None = None) -> int:
    """Create demo analyst and manager accounts if absent; refuse default passwords in HTTPS."""
    cfg = settings or get_settings()
    if cfg.cookie_secure:
        if (
            cfg.demo_analyst_password in INSECURE_DEFAULT_PASSWORDS
            or cfg.demo_manager_password in INSECURE_DEFAULT_PASSWORDS
        ):
            raise RuntimeError(
                "Refusing to seed default demo passwords when COOKIE_SECURE=true"
            )

    accounts = [
        (
            "analyst@churnbrief.local",
            cfg.demo_analyst_password,
            "Demo Analyst",
            UserRole.ANALYST,
        ),
        (
            "manager@churnbrief.local",
            cfg.demo_manager_password,
            "Demo Manager",
            UserRole.MANAGER,
        ),
    ]

    session_factory = init_db(cfg)
    created = 0
    with session_factory() as db:
        with db.begin():
            for email, password, full_name, role in accounts:
                normalized_email = email.strip().lower()
                existing = db.execute(
                    select(User).where(User.email == normalized_email)
                ).scalar_one_or_none()
                if existing is None:
                    db.add(
                        User(
                            email=normalized_email,
                            password_hash=hash_password(password),
                            full_name=full_name,
                            role=role,
                            is_active=True,
                        )
                    )
                    created += 1
    return created


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed ChurnBrief demo users.")
    parser.parse_args()
    created = seed_users()
    print(f"Seeded {created} new user account(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
