import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.db.base import Base
from app.db.session import engine
from app.models import entities
from app.api.routes.health import router as health_router
from app.api.routes.checkouts import router as checkouts_router

app = FastAPI(title=settings.app_name, version="2.1.0", description="Payment sandbox; all payment outcomes are simulated.")
app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins, allow_methods=["GET", "POST"], allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-API-Key"])
app.include_router(health_router)
app.include_router(checkouts_router)

@app.on_event("startup")
def create_development_schema():
    if settings.environment == "development":
        Base.metadata.create_all(bind=engine)

@app.get("/")
def root():
    return {"name": settings.app_name, "version": "2.1.0", "docs": "/docs", "mode": "sandbox"}
