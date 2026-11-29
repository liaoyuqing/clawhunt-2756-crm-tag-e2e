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
    # Default to the loopback address only: a review machine must not expose the API to its network.
    # Set APP_HOST (for example a container interface address) when the service really must be reachable
    # from elsewhere - that decision belongs to the deployment, not to this script.
    host = os.environ.get("APP_HOST", "::1")
    uvicorn.run("app.main:app", host=host, port=port, log_level="info")
