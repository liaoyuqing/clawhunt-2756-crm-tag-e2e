"""Apply pending migrations (thin wrapper around app.migrations_runner, the single schema path)."""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "backend"))

from app.db import engine  # noqa: E402
from app.migrations_runner import apply_migrations  # noqa: E402


def main() -> int:
    applied = apply_migrations(engine)
    for revision in applied:
        print("apply " + revision)
    print("migrations applied: " + str(len(applied)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())