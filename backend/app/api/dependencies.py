import hashlib
import hmac

from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.models.entities import Merchant


def lojista_autenticado(
    x_api_key: str = Header(default="", alias="X-API-Key"),
    db: Session = Depends(get_db),
) -> Merchant:
    if not x_api_key:
        raise HTTPException(status_code=401, detail="Chave de API obrigatória")

    hash_credencial = hashlib.sha256(x_api_key.encode()).hexdigest()
    lojista = (
        db.query(Merchant)
        .filter(Merchant.credential_hash == hash_credencial)
        .first()
    )
    if lojista is not None:
        if lojista.status != "active":
            raise HTTPException(status_code=401, detail="Chave de API desativada")
        return lojista

    # Credencial compartilhada permitida somente para o painel local de demonstração.
    if (
        settings.environment in {"development", "test"}
        and hmac.compare_digest(x_api_key, settings.payment_api_key)
    ):
        lojista = db.query(Merchant).filter(Merchant.email == "demo@example.test").first()
        if lojista is not None:
            if lojista.status != "active":
                raise HTTPException(status_code=401, detail="Lojista de demonstração desativado")
            return lojista
        lojista = Merchant(
            name="Lojista de Demonstração",
            email="demo@example.test",
            credential_hash=hash_credencial,
        )
        db.add(lojista)
        db.flush()
        return lojista

    raise HTTPException(status_code=401, detail="Chave de API inválida")


def administrador_autenticado(
    x_admin_api_key: str = Header(default="", alias="X-Admin-API-Key"),
) -> None:
    if not hmac.compare_digest(x_admin_api_key, settings.admin_api_key):
        raise HTTPException(status_code=401, detail="Chave administrativa inválida")
