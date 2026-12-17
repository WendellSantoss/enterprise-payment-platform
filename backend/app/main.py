from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.checkouts import router as checkouts_router
from app.api.routes.health import router as health_router
from app.api.routes.lojistas import router as merchants_router
from app.api.routes.webhooks import router as webhooks_router
from app.core.config import settings

app = FastAPI(
    title="Plataforma de Pagamentos Corporativos",
    version="2.4.0",
    description="Ambiente de demonstração. Todos os pagamentos são simulados.",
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
app.include_router(merchants_router)
app.include_router(webhooks_router)


@app.get("/")
def inicio():
    return {
        "name": settings.app_name,
        "version": "2.4.0",
        "docs": "/docs",
        "mode": "sandbox",
    }
