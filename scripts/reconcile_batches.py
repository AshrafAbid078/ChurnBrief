"""Reclaim expired scoring leases and dispatch stale queued batches."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
API_DIR = REPO_ROOT / "apps" / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from app.core.config import get_settings  # noqa: E402
from app.core.db import init_db  # noqa: E402
from app.workers.reconciliation import STALE_QUEUED_SECONDS, run_reconciliation  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reconcile queued and expired scoring batches.")
    parser.add_argument(
        "--min-age-seconds",
        type=int,
        default=STALE_QUEUED_SECONDS,
        help="Minimum age (seconds) for queued batches before re-dispatch (default: 60).",
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON summary.")
    args = parser.parse_args(argv)

    settings = get_settings()
    session_factory = init_db(settings)
    with session_factory() as db:
        report = run_reconciliation(
            db,
            settings=settings,
            stale_queued_seconds=args.min_age_seconds,
        )

    if args.as_json:
        payload = asdict(report)
        payload["requeued_ids"] = [str(bid) for bid in report.requeued_ids]
        payload["failed_ids"] = [str(bid) for bid in report.failed_ids]
        print(json.dumps(payload))
    else:
        print(
            "Reconciliation complete: "
            f"expired_to_queued={report.expired_to_queued} "
            f"expired_to_failed={report.expired_to_failed} "
            f"stale_queued={report.stale_queued_found} "
            f"dispatched={report.dispatched_count} "
            f"dispatch_failures={report.dispatch_failures}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
