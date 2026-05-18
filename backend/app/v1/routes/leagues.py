from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from ...db import db_session
from ...models import League, LeagueMember, User
from ...auth import get_current_uid, get_or_create_user

router = APIRouter(prefix="/leagues")


class CreateLeagueRequest(BaseModel):
    name: str = Field(min_length=2, max_length=80)


@router.post("")
def create_league(
    body: CreateLeagueRequest,
    uid: str = Depends(get_current_uid),
):
    with db_session() as db:
        user = get_or_create_user(uid, db)

        league = League(name=body.name, owner_user_id=user.id)
        db.add(league)
        db.flush()
        db.add(LeagueMember(league_id=league.id, user_id=user.id, role="owner"))
        db.commit()

        return {"league": {"id": league.id, "name": league.name}}


@router.get("")
def list_my_leagues(uid: str = Depends(get_current_uid)):
    with db_session() as db:
        user = get_or_create_user(uid, db)

        stmt = (
            select(League.id, League.name)
            .join(LeagueMember, LeagueMember.league_id == League.id)
            .where(LeagueMember.user_id == user.id)
            .order_by(League.id.desc())
        )
        rows = db.execute(stmt).all()
        return {"leagues": [{"id": r.id, "name": r.name} for r in rows]}
