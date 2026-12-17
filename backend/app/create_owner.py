"""Cria o primeiro acesso de dono: python -m app.create_owner"""

import getpass
import sys

from pydantic import ValidationError
from sqlalchemy import select

from .db import session_factory
from .models import OWNER, User
from .panel.access import NewUser, normalize_login
from .security import hash_password


def main() -> None:
    name = input("Nome: ")
    login = input("Usuário (letras, números, ponto, traço): ")
    password = getpass.getpass("Senha (mínimo de 8 caracteres): ")
    if password != getpass.getpass("Repita a senha: "):
        sys.exit("As senhas são diferentes.")
    try:
        data = NewUser(name=name, login=login, role=OWNER, password=password)
    except ValidationError as error:
        fields = {"name": "nome", "login": "usuário", "password": "senha"}
        wrong = ", ".join(fields[str(e["loc"][0])] for e in error.errors(include_input=False))
        sys.exit(f"Valor inválido: {wrong}.")

    with session_factory()() as db:
        login = normalize_login(data.login)
        if db.scalar(select(User.id).where(User.login == login)):
            sys.exit("Já existe um acesso com esse usuário.")
        password_hash = hash_password(data.password)
        db.add(User(name=data.name, login=login, role=OWNER, password_hash=password_hash, active=True))
        db.commit()
    print("Acesso de dono criado.")


if __name__ == "__main__":
    main()
