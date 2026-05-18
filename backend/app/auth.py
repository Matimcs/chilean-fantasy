"""
Autenticación via Supabase Auth (JWT HS256).

Uso en rutas:
    from .auth import get_current_uid

    @router.get("/algo")
    def mi_ruta(uid: str = Depends(get_current_uid)):
        ...

`uid` es el UUID del usuario en Supabase (claim `sub` del token).
Para obtener/crear el User local de la DB usa `get_or_create_user(uid, db)`.
"""
from __future__ import annotations

import jwt
from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from .db import db_session, SessionLocal
from .models import User
from .settings import settings


# ---------------------------------------------------------------------------
# Helpers internos
# ---------------------------------------------------------------------------

def _decode_token(token: str) -> dict:
    """Decodifica y valida un JWT de Supabase. Lanza HTTPException si falla."""
    if not settings.supabase_jwt_secret:
        raise HTTPException(
            status_code=500,
            detail="SUPABASE_JWT_SECRET no configurado en el servidor.",
        )
    try:
        return jwt.decode(
            token,
            settings.supabase_jwt_secret,
            algorithms=["HS256"],
            audience="authenticated",
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expirado.")
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status_code=401, detail=f"Token inválido: {exc}")


# ---------------------------------------------------------------------------
# Dependencias FastAPI
# ---------------------------------------------------------------------------

def get_current_uid(authorization: str | None = Header(default=None)) -> str:
    """
    Dependency que valida el Bearer token y devuelve el Supabase UID (sub).
    No toca la base de datos.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Falta header Authorization: Bearer <token>",
        )
    token = authorization.removeprefix("Bearer ").strip()
    payload = _decode_token(token)
    uid: str = payload.get("sub", "")
    if not uid:
        raise HTTPException(status_code=401, detail="Token sin claim 'sub'.")
    return uid


# ---------------------------------------------------------------------------
# Utilidad para rutas que necesitan el User de la DB
# ---------------------------------------------------------------------------

def get_or_create_user(uid: str, db: Session) -> User:
    """
    Busca el User local por supabase_uid. Si no existe lo crea.
    Llama dentro de un bloque `with db_session() as db:`.
    """
    user = db.query(User).filter(User.supabase_uid == uid).first()
    if user is None:
        user = User(supabase_uid=uid)
        db.add(user)
        db.commit()
        db.refresh(user)
    return user
