from pydantic import BaseModel
from fastapi import APIRouter, Header, HTTPException
from sqlalchemy import select

from ...db import db_session
from ...models import Entitlement, User

router = APIRouter(prefix="/purchases")


class VerifyPurchaseRequest(BaseModel):
    platform: str  # "android" | "ios"
    product_id: str
    purchase_token: str


@router.post("/verify")
def verify_purchase(body: VerifyPurchaseRequest, x_user_id: str | None = Header(default=None)):
    # TODO:
    # - Android: verificar token con Google Play Developer API
    # - iOS: verificar con App Store Server API / verifyReceipt según modelo
    # - Persistir estado de suscripción/entitlement en DB
    if not x_user_id or not x_user_id.strip():
        raise HTTPException(status_code=401, detail="Falta header X-User-Id.")
    try:
        user_id = int(x_user_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail="X-User-Id inválido.") from e

    # MVP dev: token especial para probar flujo premium sin integrar stores aún.
    if body.purchase_token != "TEST_OK":
        return {
            "ok": True,
            "verified": False,
            "reason": "Token no verificado (stub). Usa purchase_token=TEST_OK para probar.",
        }

    with db_session() as db:
        user = db.get(User, user_id)
        if user is None:
            user = User(id=user_id)
            db.add(user)
            db.commit()

        existing = db.execute(
            select(Entitlement).where(Entitlement.user_id == user_id, Entitlement.key == "premium")
        ).scalar_one_or_none()
        if existing is None:
            db.add(Entitlement(user_id=user_id, key="premium", source="test"))
            db.commit()

    return {"ok": True, "verified": True, "entitlements": ["premium"]}


