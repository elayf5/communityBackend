from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from .config import get_settings, validate_settings
from .database import engine
from .routers import admin, catalog, me, orders

settings = get_settings()
validate_settings(settings)

app = FastAPI(title="Communitea API", version="1.0.0")

# Auth uses a Bearer token (no cookies), so credentials are not needed for CORS.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(catalog.router)
app.include_router(me.router)
app.include_router(orders.router)
app.include_router(admin.router)


@app.get("/health", tags=["health"])
def health():
    """Liveness probe (use this for the load balancer health check)."""
    return {"status": "ok"}


@app.get("/health/ready", tags=["health"])
def ready():
    """Readiness probe: also checks the database connection."""
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ready"}
