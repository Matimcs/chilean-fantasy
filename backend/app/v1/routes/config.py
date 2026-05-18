from fastapi import APIRouter, Header
from sqlalchemy import select

from ...db import db_session
from ...models import Entitlement

router = APIRouter(prefix="/config")


@router.get("")
def get_config(x_user_id: str | None = Header(default=None)):
    # Config “remota” mínima para ads / features.
    user_id = None
    if x_user_id and x_user_id.strip():
        try:
            user_id = int(x_user_id)
        except ValueError:
            user_id = None

    premium = False
    if user_id is not None:
        with db_session() as db:
            ent = db.execute(
                select(Entitlement).where(Entitlement.user_id == user_id, Entitlement.key == "premium")
            ).scalar_one_or_none()
            premium = ent is not None

    # Recomendación típica:
    # - Ads habilitados si NO es premium
    # - IAP/Paywall habilitado siempre
    return {
        "adsEnabled": not premium,
        "premium": premium,
        "iapEnabled": True,
    }

