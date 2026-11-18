"""Seed placeholder retention actions (Assumed, not measured)."""

from __future__ import annotations

import argparse
import sys
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select

REPO_ROOT = Path(__file__).resolve().parents[1]
API_DIR = REPO_ROOT / "apps" / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from app.core.config import Settings, get_settings  # noqa: E402
from app.core.db import init_db  # noqa: E402
from app.modules.campaigns.models import ActionCatalog  # noqa: E402

PLACEHOLDER_ACTIONS: tuple[dict[str, object], ...] = (
    {
        "name": "10% discount for 3 months",
        "description": (
            "Assumed, not measured — placeholder assumption. "
            "Enter full estimated per-customer campaign cost including discount."
        ),
        "default_cost": Decimal("45.00"),
        "default_save_rate": Decimal("0.200"),
    },
    {
        "name": "Proactive support call",
        "description": "Assumed, not measured — placeholder assumption.",
        "default_cost": Decimal("15.00"),
        "default_save_rate": Decimal("0.120"),
    },
    {
        "name": "Contract-upgrade offer",
        "description": "Assumed, not measured — placeholder assumption.",
        "default_cost": Decimal("35.00"),
        "default_save_rate": Decimal("0.250"),
    },
    {
        "name": "Free tech-support trial",
        "description": "Assumed, not measured — placeholder assumption.",
        "default_cost": Decimal("20.00"),
        "default_save_rate": Decimal("0.150"),
    },
)


def seed_actions(settings: Settings | None = None) -> int:
    """Insert placeholder catalog actions idempotently."""
    cfg = settings or get_settings()
    session_factory = init_db(cfg)
    created = 0
    with session_factory() as db:
        with db.begin():
            for item in PLACEHOLDER_ACTIONS:
                existing = db.execute(
                    select(ActionCatalog).where(ActionCatalog.name == str(item["name"]))
                ).scalar_one_or_none()
                if existing is None:
                    db.add(
                        ActionCatalog(
                            name=str(item["name"]),
                            description=str(item["description"]),
                            default_cost=item["default_cost"],  # type: ignore[arg-type]
                            default_save_rate=item["default_save_rate"],  # type: ignore[arg-type]
                            is_active=True,
                        )
                    )
                    created += 1
    return created


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed ChurnBrief placeholder actions.")
    parser.parse_args()
    created = seed_actions()
    print(f"Seeded {created} new catalog action(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
