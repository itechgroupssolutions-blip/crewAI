"""Decision Layer backend — FastAPI application."""

from fastapi import FastAPI
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api import (
    auth,
    cases,
    companies,
    connectors,
    data_intelligence,
    evidence,
    invitations,
    orchestrator,
    overview,
    team,
)
from app.config import get_settings
from app.core.errors import global_exception_handler
from app.core.logging import setup_logging
from app.core.middleware import RequestIdMiddleware, SecurityHeadersMiddleware
from app.db.session import _engine, init_db

settings = get_settings()
setup_logging("INFO")

app = FastAPI(
    title="Decision Layer API",
    description="Enterprise financial-intelligence and decision-support platform — backend",
    version="0.1.0",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

# Local/dev convenience. In production, schema comes from Supabase migrations.
if settings.database_url.startswith("sqlite"):
    init_db()

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RequestIdMiddleware)

app.add_exception_handler(Exception, global_exception_handler)


# Consistent 422 validation body (FastAPI default already returns {"detail": [...]};
# keep it but never leak internals beyond field-level detail).
@app.exception_handler(RequestValidationError)
async def _validation_handler(_request, exc):
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(exc.errors())})


@app.exception_handler(404)
async def _not_found(_request, _exc):
    return JSONResponse(status_code=404, content={"detail": "Not found"})


@app.get("/healthz")
async def healthz():
    return {"status": "ok", "service": "decision-layer", "version": "0.1.0"}


@app.get("/readyz")
async def readyz():
    """Readiness: proves the database is reachable. 503 if not."""
    from sqlalchemy.exc import SQLAlchemyError

    try:
        with _engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return JSONResponse(status_code=503, content={"status": "unavailable"})
    return {"status": "ready"}


@app.get("/api/health")
async def api_health():
    return {"status": "ok"}


app.include_router(auth.router, prefix="/api")
app.include_router(companies.router, prefix="/api")
app.include_router(invitations.router, prefix="/api")
app.include_router(cases.router, prefix="/api")
app.include_router(team.router, prefix="/api")
app.include_router(overview.router, prefix="/api")
app.include_router(evidence.router, prefix="")
app.include_router(orchestrator.router, prefix="/api")
app.include_router(data_intelligence.router, prefix="/api")
app.include_router(connectors.router, prefix="/api")
