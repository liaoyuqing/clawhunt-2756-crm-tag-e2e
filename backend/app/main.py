"""ASGI entry point: API plus the prebuilt workbench bundle."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .api import router
from .config import load_settings
from .db import SessionLocal, engine
from .migrations_runner import apply_migrations
from .seed import needs_seed, seed


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = load_settings()
    # Same schema path as tools/migrate.py and the CLI: no divergence between manual and test runs.
    apply_migrations(engine)
    if settings.seed_on_startup:
        with SessionLocal() as session:
            if needs_seed(session):
                seed(session)
    yield


app = FastAPI(title="CRM companies workbench", version="1.0.0", lifespan=lifespan)
app.include_router(router)

_settings = load_settings()
if _settings.static_dir.exists():
    app.mount("/assets", StaticFiles(directory=_settings.static_dir / "assets"), name="assets")

    @app.get("/crm/companies")
    def spa() -> FileResponse:
        return FileResponse(_settings.static_dir / "index.html")

    @app.get("/")
    def root() -> FileResponse:
        return FileResponse(_settings.static_dir / "index.html")

else:  # the bundle has not been built yet; keep the API usable and say so plainly.
    @app.get("/crm/companies")
    def spa_missing() -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content={"detail": "frontend bundle not built; run the build step described in README"},
        )
