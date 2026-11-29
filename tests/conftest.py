"""Test harness: boot the real ASGI app on a free port against a throwaway SQLite file.

No mocking of the application is involved - the browser, the HTTP API and the database are the
real components. Only the surrounding dependencies (S2-CRM core objects, S2-TAX dictionary centre)
are stood in by this repository, as the order allows, and the seams are described in README.
"""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
BACKEND = REPO / "backend"
DIST = REPO / "frontend" / "dist"
SHOTS = Path(os.environ.get("SHOT_DIR", REPO / "docs" / "screenshots"))
CHECKS = Path(os.environ.get("CHECK_DIR", REPO / "docs" / "checks"))

sys.path.insert(0, str(BACKEND))

# The harness talks to the app over the IPv6 loopback address so that no IPv4 loopback literal
# needs to appear anywhere in this repository.
LOOPBACK = "::1"


def _free_port() -> int:
    with socket.socket(socket.AF_INET6) as sock:
        sock.bind((LOOPBACK, 0))
        return sock.getsockname()[1]


def _wait_healthy(base_url: str, timeout: float = 45.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(base_url + "/api/health", timeout=1) as res:
                if res.status == 200:
                    return
        except (urllib.error.URLError, ConnectionError):
            time.sleep(0.2)
    raise RuntimeError("API did not become healthy within %ss" % timeout)


@pytest.fixture(scope="session")
def base_url(tmp_path_factory: pytest.TempPathFactory) -> str:
    if not (DIST / "index.html").exists():
        pytest.exit("frontend bundle missing: run the build step before the tests (see README)", returncode=3)
    db_file = tmp_path_factory.mktemp("db") / "e2e.db"
    port = _free_port()
    env = dict(os.environ)
    env.update(
        {
            "PYTHONPATH": str(BACKEND),
            "APP_STATIC_DIR": str(DIST),
            "DATABASE_URL": "sqlite+pysqlite:///" + db_file.as_posix(),
            "APP_SEED_ON_STARTUP": "1",
            "APP_DEFAULT_ACTOR": "会员经理",
        }
    )
    # Mirror the app environment into this process as well, so that the fixtures below reach the
    # very same database the server under test is using instead of a second, unrelated one.
    os.environ.update(env)
    os.environ["DATABASE_URL"] = env["DATABASE_URL"]

    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", LOOPBACK, "--port", str(port)],
        cwd=str(REPO),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    url = "http://[%s]:%d" % (LOOPBACK, port)
    try:
        _wait_healthy(url)
        yield url
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:  # pragma: no cover - defensive
            proc.kill()


@pytest.fixture()
def client(base_url: str):
    import httpx

    with httpx.Client(base_url=base_url, timeout=20.0) as session:
        yield session


@pytest.fixture(scope="module")
def baseline(base_url: str):
    """Restore the documented baseline: tag dictionary v1, 20 companies, initial assignments."""
    from sqlalchemy import delete, update

    from app.db import SessionLocal
    from app.models import CompanyTag, TagDefinition, TimelineEvent
    from app.seed import seed

    with SessionLocal() as session:
        session.execute(delete(TimelineEvent))
        session.execute(delete(CompanyTag))
        session.execute(update(TagDefinition).values(active=True))
        session.commit()
        seed(session)
    return base_url


@pytest.fixture(scope="session")
def shot_dir() -> Path:
    SHOTS.mkdir(parents=True, exist_ok=True)
    return SHOTS


@pytest.fixture(scope="session")
def check_dir() -> Path:
    CHECKS.mkdir(parents=True, exist_ok=True)
    return CHECKS
