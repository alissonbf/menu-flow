"""Entrada no painel e acessos da equipe."""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Cookie, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import COURIER, OWNER, LoginSession, Order, User
from ..orders import ACCEPTED
from ..security import AttemptLimiter, check_password, hash_password, hash_token, new_token
from ..common import SESSION_COOKIE, CurrentUser, Db, Id, Name, OwnerOnly, get_or_404

SESSION_DAYS = 30
ATTEMPTS_PER_LOGIN = 5
ATTEMPTS_PER_ADDRESS = 30

router = APIRouter()

Password = Annotated[str, Field(min_length=8, max_length=128)]
Role = Literal["owner", "attendant", "courier"]


def normalize_login(value: str) -> str:
    return value.strip().lower()


class Credentials(BaseModel):
    login: str = Field(max_length=80)
    password: str = Field(max_length=128)


class PasswordChange(BaseModel):
    current: str = Field(max_length=128)
    new: Password


class NewUser(BaseModel):
    name: Name
    login: str = Field(pattern=r"^\s*[A-Za-z0-9._-]{3,40}\s*$")
    role: Role
    password: Password


class UserChange(BaseModel):
    name: Name
    role: Role
    active: bool
    password: Password | None = None


def user_out(user: User) -> dict:
    return {
        "id": user.id,
        "name": user.name,
        "login": user.login,
        "role": user.role,
        "active": user.active,
    }


def check_attempt(request: Request, login: str) -> tuple:
    """Conta a tentativa antes de conferir a senha, para valer com pedidos simultâneos."""
    limiter: AttemptLimiter = request.app.state.attempts
    address = request.client.host if request.client else ""
    key = ("login", address, login)
    if not limiter.allow({key: ATTEMPTS_PER_LOGIN, ("address", address): ATTEMPTS_PER_ADDRESS}):
        raise HTTPException(429, "Muitas tentativas. Espere 15 minutos e tente de novo.")
    return key


def start_session(body: Credentials, request: Request, db: Session) -> tuple[User, str]:
    """Confere a senha e abre a sessão. Usada pelo painel e pelo aplicativo."""
    login = normalize_login(body.login)
    key = check_attempt(request, login)
    user = None
    if "\x00" not in login:
        user = db.scalar(select(User).where(User.login == login, User.active))
    if not check_password(body.password, user and user.password_hash):
        raise HTTPException(400, "Usuário ou senha incorretos.")
    request.app.state.attempts.clear(key)

    now = datetime.now(UTC)
    token = new_token()
    db.execute(delete(LoginSession).where(LoginSession.expires_at <= now))
    db.add(
        LoginSession(
            token_hash=hash_token(token),
            user_id=user.id,
            expires_at=now + timedelta(days=SESSION_DAYS),
        )
    )
    return user, token


@router.post("/session")
def sign_in(body: Credentials, request: Request, response: Response, db: Db):
    user, token = start_session(body, request, db)
    if user.role == COURIER:
        db.rollback()
        raise HTTPException(403, "Este acesso é do aplicativo do entregador.")
    db.commit()
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_DAYS * 86_400,
        path="/api/panel",
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
    )
    return user_out(user)


@router.get("/session")
def who_am_i(user: CurrentUser):
    return user_out(user)


@router.delete("/session", status_code=204)
def sign_out(db: Db, token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None):
    if token:
        db.execute(delete(LoginSession).where(LoginSession.token_hash == hash_token(token)))
        db.commit()
    response = Response(status_code=204)
    response.delete_cookie(SESSION_COOKIE, path="/api/panel")
    return response


@router.put("/session/password", status_code=204)
def change_password(
    body: PasswordChange,
    request: Request,
    user: CurrentUser,
    db: Db,
    token: Annotated[str, Cookie(alias=SESSION_COOKIE)],
):
    key = check_attempt(request, user.login)
    if not check_password(body.current, user.password_hash):
        raise HTTPException(400, "A senha atual está incorreta.")
    request.app.state.attempts.clear(key)
    user.password_hash = hash_password(body.new)
    # Mantém só o aparelho que trocou a senha.
    db.execute(
        delete(LoginSession).where(
            LoginSession.user_id == user.id, LoginSession.token_hash != hash_token(token)
        )
    )
    db.commit()
    return Response(status_code=204)


@router.get("/team", dependencies=[OwnerOnly])
def list_team(db: Db):
    users = db.scalars(select(User).order_by(User.active.desc(), User.name, User.id))
    return [user_out(user) for user in users]


@router.post("/team", status_code=201, dependencies=[OwnerOnly])
def add_user(body: NewUser, db: Db):
    user = User(
        name=body.name,
        login=normalize_login(body.login),
        role=body.role,
        password_hash=hash_password(body.password),
        active=True,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        raise HTTPException(409, "Já existe um acesso com esse usuário.")
    return user_out(user)


@router.put("/team/{id}", dependencies=[OwnerOnly])
def change_user(id: Id, body: UserChange, me: CurrentUser, db: Db):
    # Trava os donos: dois deles não podem se remover ao mesmo tempo.
    owners = db.scalars(
        select(User).where(User.role == OWNER, User.active).order_by(User.id).with_for_update()
    ).all()
    user = get_or_404(db, User, id, lock=True)
    if user.id == me.id and body.password:
        raise HTTPException(409, "Para trocar a sua senha, use Minha senha.")
    stays_owner = body.role == OWNER and body.active
    if not stays_owner and all(owner.id == user.id for owner in owners):
        raise HTTPException(409, "O restaurante precisa de pelo menos um dono ativo.")

    if user.role == COURIER and not (body.role == COURIER and body.active):
        delivering = select(Order.id).where(Order.courier_id == user.id, Order.status.in_(ACCEPTED))
        if db.scalar(delivering.limit(1)):
            raise HTTPException(409, "Este entregador tem pedidos. Passe-os para outro antes.")

    if body.password or body.role != user.role or not body.active:
        db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    user.name, user.role, user.active = body.name, body.role, body.active
    if body.password:
        user.password_hash = hash_password(body.password)
    db.commit()
    return user_out(user)
