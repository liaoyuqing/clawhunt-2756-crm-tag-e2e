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
    uvicorn.run("app.main:app", host=os.environ.get("APP_HOST", "::1"), port=port, log_level="info")
