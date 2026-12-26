from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
import asyncio

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .auth import api_key_middleware
from .config import get_settings
from .errors import ApiError, UpstreamError
from .timeutils import is_market_open, today_npt
from .upstream import close_client
from .cache import get_cache
from .routers.nepse import router
from .routers.catalog import router as catalog_router
from .routers.api_keys import router as api_keys_router
from .routers.batch import router as batch_router
from .routers.bundles import router as bundles_router
from .routers.analytics import router as analytics_router
from .routers.v2 import router as v2_router
from .services.raw_datasets import DATASETS
from .services.api_keys import get_key_store

_STATIC_DIR = Path(__file__).resolve().parent / "static"
_SITE_HTML = _STATIC_DIR / "site.html"
_EXPLORER_HTML = _STATIC_DIR / "explorer.html"


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(_warmup())
    try:
        yield
    finally:
        task.cancel()
        await close_client()


async def _warmup():
    """Warm the most recent broker aggregation days in the background."""
    settings = get_settings()
    if settings.warm_days <= 0:
        return
    try:
        await asyncio.sleep(2.5)
        from .services.brokers import warm_period
        await warm_period("30D", settings.warm_days)
    except asyncio.CancelledError:
        return
    except Exception:
        return


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="NEPSE Data API (local, free, unlimited requests)",
        description=(
            "Drop-in replacement for ShareHub NEPSE Data API — no key, no rate limits, "
            "no allow-list — plus a full-field raw dataset catalog and live explorer."
        ),
        version="1.3.0",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url=None,
        openapi_url="/openapi.json",
    )
    # Middleware order: key auth runs inside GZip inside CORS so error envelopes
    # and gzip responses keep CORS headers.
    app.middleware("http")(api_key_middleware)
    app.add_middleware(GZipMiddleware, minimum_size=800)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(ApiError)
    async def api_error_handler(request: Request, exc: ApiError):
        return JSONResponse(status_code=exc.status, content=exc.to_dict())

    @app.exception_handler(UpstreamError)
    async def upstream_error_handler(request: Request, exc: UpstreamError):
        return JSONResponse(status_code=exc.status, content=exc.to_dict())

    @app.exception_handler(Exception)
    async def unhandled_handler(request: Request, exc: Exception):
        return JSONResponse(
            status_code=500,
            content={"success": False, "code": "INTERNAL_ERROR", "message": str(exc)[:200], "data": None, "mask": None},
        )

    app.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")
    app.include_router(router, prefix="/data/api/v1/nepse-data")
    # Extended V2 API is served at the root (canonical, as documented in the
    # V2 tests) and through convenient compatibility aliases.
    app.include_router(v2_router)
    app.include_router(catalog_router)
    app.include_router(api_keys_router)
    app.include_router(batch_router)
    app.include_router(bundles_router)
    app.include_router(analytics_router)
    app.include_router(v2_router, prefix="/v2", include_in_schema=False)
    app.include_router(v2_router, prefix="/data/api/v2/nepse-data", include_in_schema=False)

    @app.get("/", include_in_schema=False)
    async def home_site():
        return FileResponse(_SITE_HTML, media_type="text/html; charset=utf-8")

    @app.get("/explorer", include_in_schema=False)
    async def explorer():
        return FileResponse(_EXPLORER_HTML, media_type="text/html; charset=utf-8")

    @app.get("/health", include_in_schema=False)
    async def health():
        c = get_cache().stats()
        return {
            "status": "ok",
            "now": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "marketOpen": is_market_open(),
            "cache": c,
            "asOf": today_npt(),
            "datasets": len(DATASETS),
            "explorer": "/explorer",
            "apiKeyRequired": bool(settings.require_key),
            "apiKeys": get_key_store().count(),
        }

    return app


app = create_app()
