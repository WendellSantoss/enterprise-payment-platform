from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.api.routes.health import router as health_router

app = FastAPI(title="Enterprise Payment Platform", version="2.0.0", description="Payment sandbox; all payment outcomes are simulated.")
app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins, allow_methods=["GET", "POST"], allow_headers=["Authorization", "Content-Type", "Idempotency-Key"])
app.include_router(health_router)

@app.get("/")
def root(): return {"name": "Enterprise Payment Platform", "version": "2.0.0", "docs": "/docs"}
