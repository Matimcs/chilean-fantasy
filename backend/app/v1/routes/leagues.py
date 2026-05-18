from pydantic import BaseModel, Field
from fastapi import APIRouter, Header, HTTPException
from sqlalchemy import select

from ...db import db_session
from ...models import League, LeagueMember, User

router = APIRouter(prefix="/leagues")


class CreateLeagueRequest(BaseModel):
    name: str = Field(min_length=2, max_length=80)


def _get_user_id(x_user_id: str | None) -> int:
    if not x_user_id or not x_user_id.strip():
        raise HTTPException(
            status_code=401,
            detail="Falta header X-User-Id (en MVP usamos esto como auth temporal).",
        )
    try:
        return int(x_user_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail="X-User-Id inválido.") from e


@router.post("")
def create_league(body: CreateLeagueRequest, x_user_id: str | None = Header(default=None)):
    user_id = _get_user_id(x_user_id)
    with db_session() as db:
        user = db.get(User, user_id)
        if user is None:
            # MVP: crear usuario si no existe
            user = User(id=user_id)
            db.add(user)
            db.commit()

        league = League(name=body.name, owner_user_id=user_id)
        db.add(league)
        db.flush()
        db.add(LeagueMember(league_id=league.id, user_id=user_id, role="owner"))
        db.commit()

        return {"league": {"id": league.id, "name": league.name}}


@router.get("")
def list_my_leagues(x_user_id: str | None = Header(default=None)):
    user_id = _get_user_id(x_user_id)
    with db_session() as db:
        stmt = (
            select(League.id, League.name)
            .join(LeagueMember, LeagueMember.league_id == League.id)
            .where(LeagueMember.user_id == user_id)
            .order_by(League.id.desc())
        )
        rows = db.execute(stmt).all()
        return {"leagues": [{"id": r.id, "name": r.name} for r in rows]}

