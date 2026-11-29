"""Run the API for local review (no build step needed for the API itself)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "backend"))

if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("APP_PORT", "8000"))
    # "::" is the wildcard of the IPv6 stack and, on every mainstream OS, also accepts IPv4-mapped
    # connections, so one default works on dual-stack and IPv4-only runners alike. Override with APP_HOST.
    uvicorn.run("app.main:app", host=os.environ.get("APP_HOST", "::"), port=port, log_level="info")
