from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.api.routes.health import router as health_router
from app.api.routes.checkouts import admin_router, router as checkouts_router

app = FastAPI(
    title=settings.app_name,
    version="2.3.0",
    description="Payment sandbox; all payment outcomes are simulated.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_methods=["GET", "POST"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "Idempotency-Key",
        "X-API-Key",
        "X-Admin-API-Key",
    ],
)
app.include_router(health_router)
app.include_router(checkouts_router)
app.include_router(admin_router)


@app.get("/")
def root():
    return {
        "name": settings.app_name,
        "version": "2.3.0",
        "docs": "/docs",
        "mode": "sandbox",
    }
