import hashlib
import secrets

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.dependencies import lojista_autenticado
from app.db.session import get_db
from app.models.entities import Merchant, WebhookDelivery, WebhookEndpoint
from app.schemas.checkout import WebhookEndpointCreate

router = APIRouter(prefix="/api/v1/webhooks", tags=["Webhooks de demonstração"])


@router.post("/endpoints", status_code=201)
def criar_destino_webhook(
    payload: WebhookEndpointCreate,
    db: Session = Depends(get_db),
    lojista: Merchant = Depends(lojista_autenticado),
):
    endereco = str(payload.url)
    existente = (
        db.query(WebhookEndpoint)
        .filter(
            WebhookEndpoint.merchant_id == lojista.id,
            WebhookEndpoint.url == endereco,
        )
        .first()
    )
    if existente is not None:
        raise HTTPException(status_code=409, detail="Este endereço já está cadastrado")

    segredo = "whsec_test_" + secrets.token_urlsafe(32)
    destino = WebhookEndpoint(
        merchant_id=lojista.id,
        url=endereco,
        secret_hash=hashlib.sha256(segredo.encode()).hexdigest(),
        enabled=True,
    )
    db.add(destino)
    db.commit()
    db.refresh(destino)
    return {
        "id": destino.id,
        "url": destino.url,
        "enabled": destino.enabled,
        "secret": segredo,
        "notice": "Guarde este segredo. Ele não será exibido novamente.",
        "delivery_mode": "outbox_only",
    }


@router.get("/endpoints")
def listar_destinos_webhook(
    db: Session = Depends(get_db),
    lojista: Merchant = Depends(lojista_autenticado),
):
    destinos = (
        db.query(WebhookEndpoint)
        .filter(WebhookEndpoint.merchant_id == lojista.id)
        .order_by(WebhookEndpoint.id.desc())
        .all()
    )
    return [
        {"id": destino.id, "url": destino.url, "enabled": destino.enabled}
        for destino in destinos
    ]


@router.get("/deliveries")
def listar_eventos_pendentes(
    db: Session = Depends(get_db),
    lojista: Merchant = Depends(lojista_autenticado),
):
    entregas = (
        db.query(WebhookDelivery)
        .join(WebhookEndpoint, WebhookDelivery.endpoint_id == WebhookEndpoint.id)
        .filter(WebhookEndpoint.merchant_id == lojista.id)
        .order_by(WebhookDelivery.id.desc())
        .limit(100)
        .all()
    )
    return [
        {
            "id": entrega.id,
            "event_type": entrega.event_type,
            "payload": entrega.payload,
            "status": entrega.status,
            "attempts": entrega.attempts,
        }
        for entrega in entregas
    ]
