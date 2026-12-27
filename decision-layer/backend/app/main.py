"""Decision Layer backend — FastAPI application."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import auth, cases, companies, data_intelligence, invitations, orchestrator, overview, team
from app.config import get_settings
from app.db.session import init_db

settings = get_settings()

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
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(404)
async def _not_found(_request, _exc):
    return JSONResponse(status_code=404, content={"detail": "Not found"})


@app.get("/healthz")
async def healthz():
    return {"status": "ok", "service": "decision-layer", "version": "0.1.0"}


@app.get("/api/health")
async def api_health():
    return {"status": "ok"}


app.include_router(auth.router, prefix="/api")
app.include_router(companies.router, prefix="/api")
app.include_router(invitations.router, prefix="/api")
app.include_router(cases.router, prefix="/api")
app.include_router(team.router, prefix="/api")
app.include_router(overview.router, prefix="/api")
app.include_router(orchestrator.router, prefix="/api")
app.include_router(data_intelligence.router, prefix="/api")
