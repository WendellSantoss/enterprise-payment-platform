import json

from sqlalchemy.orm import Session

from app.models.entities import WebhookDelivery, WebhookEndpoint


def registrar_evento_webhook(
    db: Session,
    lojista_id: int,
    tipo_evento: str,
    dados: dict,
) -> None:
    """Registra eventos pendentes na caixa de saída do lojista.

    Esta função não realiza chamadas HTTP. O envio ficará a cargo de um
    trabalhador de entregas em uma etapa futura do projeto.
    """
    destinos = (
        db.query(WebhookEndpoint)
        .filter(
            WebhookEndpoint.merchant_id == lojista_id,
            WebhookEndpoint.enabled.is_(True),
        )
        .all()
    )

    for destino in destinos:
        db.add(
            WebhookDelivery(
                endpoint_id=destino.id,
                event_type=tipo_evento,
                payload=json.dumps(dados, ensure_ascii=False),
                status="pending",
                attempts=0,
            )
        )
