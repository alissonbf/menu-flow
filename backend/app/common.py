import unicodedata
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, Path
from pydantic import AfterValidator, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .models import COURIER, OWNER, LoginSession, User
from .security import hash_token

SESSION_COOKIE = "menu_flow_session"
MAX_ID = 2**31 - 1


def _printable(value: str) -> str:
    # O PostgreSQL recusa o caractere nulo, e os de controle não servem para nomes.
    if any(unicodedata.category(char) == "Cc" and char != "\n" for char in value):
        raise ValueError("caractere inválido")
    return value


def text(max_length: int, min_length: int = 0):
    constraints = StringConstraints(
        strip_whitespace=True, min_length=min_length, max_length=max_length
    )
    return Annotated[str, constraints, AfterValidator(_printable)]


Name = text(80, min_length=1)
Cents = Annotated[int, Field(strict=True, ge=0, le=1_000_000)]
BodyId = Annotated[int, Field(strict=True, ge=1, le=MAX_ID)]
Id = Annotated[int, Path(ge=1, le=MAX_ID)]
Db = Annotated[Session, Depends(get_db)]


def find_user(db: Session, token: str | None) -> User | None:
    if not token:
        return None
    return db.scalar(
        select(User)
        .join(LoginSession, LoginSession.user_id == User.id)
        .where(
            LoginSession.token_hash == hash_token(token),
            LoginSession.expires_at > datetime.now(UTC),
            User.active,
        )
    )


def current_user(
    db: Db, token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None
) -> User:
    """Quem usa o painel: dono ou atendente."""
    user = find_user(db, token)
    if user is None or user.role == COURIER:
        raise HTTPException(401, "Entre de novo para continuar.")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def require_owner(user: CurrentUser) -> User:
    if user.role != OWNER:
        raise HTTPException(403, "Só o dono pode fazer isso.")
    return user


OwnerOnly = Depends(require_owner)


def get_or_404[T](db: Session, model: type[T], id: object, *, lock: bool = False) -> T:
    found = db.get(model, id, with_for_update=lock or None)
    if found is None:
        raise HTTPException(404, "Não encontrado. Atualize a página.")
    return found


def apply_order(rows: list, ids: list[int]) -> None:
    by_id = {row.id: row for row in rows}
    if len(ids) != len(by_id) or set(ids) != set(by_id):
        raise HTTPException(409, "A lista mudou. Atualize a página e tente de novo.")
    for position, id in enumerate(ids):
        by_id[id].position = position
