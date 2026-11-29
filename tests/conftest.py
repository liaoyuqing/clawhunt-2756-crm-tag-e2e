"""Test harness: boot the real ASGI app on a free port against a throwaway SQLite file.

The browser, the HTTP API and the database are the real components; nothing about the application is
mocked. Only the not-yet-available surrounding systems (S2-CRM core objects, S2-TAX dictionary centre)
are represented inside this repository, and those seams are described in README section 5.

Determinism rules enforced here:
  * one server process per test session, started once and stopped once, so no port is rebound mid-run;
  * the port is taken by binding and is only accepted after the health probe answers from our own app;
  * every run uses a brand new SQLite file in a pytest temp directory, so no state survives a run;
  * schema creation goes through app.migrations_runner exactly like tools/migrate.py does, so the test
    database and a hand-made database have the same shape (there is no create_all-only path).
"""
from __future__ import annotations

import json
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

# The harness binds the loopback address of whatever address family the runner has. TEST_HOST lets an
# IPv4-only runner supply its own loopback literal, so the suite never depends on one stack being present.
LOOPBACK = os.environ.get("TEST_HOST", "::1")
ADDRESS_FAMILY = socket.AF_INET6 if ":" in LOOPBACK else socket.AF_INET
# PostgreSQL 16 is the design target. TEST_DB_URL points the whole suite at it; without that variable a
# throwaway SQLite file is used, so the suite also runs offline with zero services available.
TEST_DB_URL = os.environ.get("TEST_DB_URL", "").strip()
MAX_PORT_ATTEMPTS = 8


def _free_port() -> int:
    """Ask the OS for an unused port and hand it straight to the server we are about to start."""
    with socket.socket(ADDRESS_FAMILY) as sock:
        sock.bind((LOOPBACK, 0))
        return sock.getsockname()[1]


def _probe(base_url: str) -> dict | None:
    try:
        with urllib.request.urlopen(base_url + "/api/health", timeout=1) as res:
            if res.status != 200:
                return None
            return json.loads(res.read().decode("utf-8"))
    except (urllib.error.URLError, ConnectionError, ValueError):
        return None


def _wait_healthy(base_url: str, timeout: float = 60.0) -> dict:
    """Wait until OUR app answers: the reported app name must match this repository."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        payload = _probe(base_url)
        if payload and payload.get("ok") is True and payload.get("app") == "crm-companies-workbench":
            return payload
        time.sleep(0.2)
    raise RuntimeError("API did not become healthy within %ss" % timeout)


def _start_server(db_file: Path | None, database_url: str) -> tuple[subprocess.Popen, str]:
    """Start uvicorn on a free port; retry on a different port if the OS raced us to it."""
    if not database_url:
        database_url = "sqlite+pysqlite:///" + db_file.as_posix()
    last_error = ""
    for _ in range(MAX_PORT_ATTEMPTS):
        port = _free_port()
        env = dict(os.environ)
        env.update(
            {
                "PYTHONPATH": str(BACKEND),
                "APP_STATIC_DIR": str(DIST),
                "DATABASE_URL": database_url,
                "APP_SEED_ON_STARTUP": "1",
                "APP_DEFAULT_ACTOR": "会员经理",
            }
        )
        proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--host", LOOPBACK, "--port", str(port)],
            cwd=str(REPO),
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        if ":" in LOOPBACK:
            url = "http://[%s]:%d" % (LOOPBACK, port)
        else:
            url = "http://%s:%d" % (LOOPBACK, port)
        try:
            health = _wait_healthy(url)
            # The harness asserts against the same database the server holds open: export its URL and
            # require that the process reports the very schema revision this checkout defines.
            os.environ["DATABASE_URL"] = env["DATABASE_URL"]
            from app.db import engine as harness_engine
            from app.migrations_runner import current_revision

            if not health.get("schema") or health["schema"] != current_revision(harness_engine):
                raise RuntimeError("server process and harness disagree about the database")
            return proc, url
        except RuntimeError as exc:
            last_error = str(exc)
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
    raise RuntimeError("could not start the API on a free port: " + last_error)


@pytest.fixture(scope="session")
def base_url(tmp_path_factory: pytest.TempPathFactory) -> str:
    if not (DIST / "index.html").exists():
        pytest.exit("frontend bundle missing: run the build step before the tests (see README)", returncode=3)
    if TEST_DB_URL:
        # PostgreSQL 16 was supplied: the server and the assertions share it, and its schema comes from
        # the same migrations runner, so the integrated path is exercised end to end.
        proc, url = _start_server(None, TEST_DB_URL)
    else:
        db_file = tmp_path_factory.mktemp("db") / "e2e.db"
        proc, url = _start_server(db_file, "")
    try:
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
    """Restore the documented baseline: tag dictionary v1, 20 companies, initial assignments.

    The reset uses the very same session factory and migration runner the application uses, so it cannot
    drift from the production code path, and it commits before any assertion runs.
    """
    from sqlalchemy import delete, update

    from app.db import SessionLocal, engine
    from app.migrations_runner import apply_migrations
    from app.models import CompanyTag, TagDefinition, TimelineEvent
    from app.seed import seed

    apply_migrations(engine)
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