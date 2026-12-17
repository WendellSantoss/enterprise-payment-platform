import hashlib
import secrets

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.dependencies import administrador_autenticado
from app.db.session import get_db
from app.models.entities import AuditLog, Merchant
from app.schemas.checkout import MerchantCreate

router = APIRouter(
    prefix="/api/v1/administracao/lojistas",
    tags=["Administração de lojistas"],
    dependencies=[Depends(administrador_autenticado)],
)


@router.post("", status_code=201)
def criar_lojista(payload: MerchantCreate, db: Session = Depends(get_db)):
    existente = db.query(Merchant).filter(Merchant.email == payload.email).first()
    if existente is not None:
        raise HTTPException(status_code=409, detail="Já existe um lojista com este e-mail")

    chave_api = "ep_test_" + secrets.token_urlsafe(32)
    lojista = Merchant(
        name=payload.name,
        email=payload.email,
        credential_hash=hashlib.sha256(chave_api.encode()).hexdigest(),
        status="active",
    )
    db.add(lojista)
    db.flush()
    db.add(
        AuditLog(
            merchant_id=lojista.id,
            actor="chave-administrativa",
            action="lojista.criado",
            resource_type="lojista",
            resource_id=str(lojista.id),
            metadata_json="{}",
        )
    )
    db.commit()
    return {
        "id": lojista.id,
        "nome": lojista.name,
        "email": lojista.email,
        "chave_api": chave_api,
        "aviso": "Copie esta chave agora. Ela não será exibida novamente.",
    }


@router.post("/{lojista_id}/desativar")
def desativar_lojista(lojista_id: int, db: Session = Depends(get_db)):
    lojista = db.query(Merchant).filter(Merchant.id == lojista_id).first()
    if lojista is None:
        raise HTTPException(status_code=404, detail="Lojista não encontrado")

    lojista.status = "inactive"
    db.add(
        AuditLog(
            merchant_id=lojista.id,
            actor="chave-administrativa",
            action="lojista.desativado",
            resource_type="lojista",
            resource_id=str(lojista.id),
            metadata_json="{}",
        )
    )
    db.commit()
    return {"id": lojista.id, "situacao": "inativo"}
