"""Dados de teste da versão offline, e o atalho para rodá-la: python -m app.demo

O atalho liga MENU_FLOW_OFFLINE, mostra os endereços e inicia o servidor.

O arquivo do repositório traz a equipe, o cardápio, os horários e os bairros. Os
dados do restaurante, os clientes e os pedidos são criados na primeira execução, com
as datas de agora: assim o repositório não guarda nada com cara de dado pessoal.
"""

import argparse
import os
import secrets
import shutil
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from .db import create_tables, session_factory
from .models import (
    ATTENDANT,
    COURIER,
    DELIVERED,
    OUT,
    OWNER,
    PAID,
    PREPARING,
    READY,
    Category,
    Item,
    ItemOptionGroup,
    Neighborhood,
    OpeningHours,
    Option,
    OptionGroup,
    Order,
    OrderLine,
    Photo,
    Restaurant,
    Trip,
    User,
)
from .orders import add_refund
from .panel.settings import name_key
from .security import hash_password

IMAGES = Path(__file__).parent / "demo_images"
# Banco pronto, no repositório, e a cópia em uso, fora dele.
TEST_DATA = Path(__file__).parent / "demo.sqlite3"
DATABASE = Path(__file__).resolve().parent.parent / "data" / "demo.sqlite3"
# Pública de propósito: estes acessos só existem na demonstração.
PASSWORD = "demonstracao"
FEE = 890

TEAM = [
    ("Helena Bortolini", "helena", OWNER),
    ("Lucas Ferraz", "lucas", ATTENDANT),
    ("Marcos Teles", "marcos", COURIER),
    ("Rita Souza", "rita", COURIER),
]
NEIGHBORHOODS = [
    "Bela Vista",
    "Cerqueira César",
    "Consolação",
    "Higienópolis",
    "Jardim Paulista",
    "Liberdade",
    "Paraíso",
    "Pinheiros",
    "Vila Mariana",
]
SIZE, CRUST, EXTRAS, FLAVOR = "Tamanho", "Borda", "Adicionais", "Sabor"
GROUPS = {
    SIZE: (1, 1, [("Individual, 4 fatias", 0), ("Grande, 8 fatias", 2600)]),
    CRUST: (0, 1, [("Requeijão cremoso", 900), ("Muçarela de búfala", 1200)]),
    EXTRAS: (0, 3, [("Queijo ralado na hora", 500), ("Rúcula fresca", 400), ("Azeite de ervas", 800)]),
    FLAVOR: (1, 1, [("Limão-siciliano", 0), ("Limão-siciliano com hortelã", 0)]),
}
# Nome, descrição, preço, grupos de opções e ilustração.
MENU = {
    "Entradas": [
        ("Bruschetta de tomate", "Pão italiano na brasa, tomate maduro, alho e manjericão", 2900, [], "bruschetta"),
    ],
    "Pizzas": [
        ("Margherita", "Molho de tomate, muçarela e manjericão", 4600, [SIZE, CRUST, EXTRAS], "margherita"),
        ("Calabresa artesanal", "Linguiça calabresa da casa, muçarela e azeitonas", 4900, [SIZE, CRUST, EXTRAS], "calabresa"),
        ("Quatro queijos", "Muçarela, gorgonzola, parmesão e provolone", 5400, [SIZE, CRUST], "quatro-queijos"),
        ("Presunto cru e rúcula", "Presunto cru, rúcula fresca e lascas de queijo", 5900, [SIZE, CRUST], "presunto-rucula"),
    ],
    "Massas": [
        ("Lasanha à bolonhesa", "Massa fresca, carne cozida por seis horas e molho branco", 5200, [EXTRAS], "lasanha"),
        ("Nhoque gratinado", "Nhoque de batata, molho de tomate e muçarela", 4800, [EXTRAS], "nhoque"),
        ("Talharim com cogumelos", "Cogumelos salteados, presunto e creme de leite fresco", 5600, [EXTRAS], "talharim"),
    ],
    "Sobremesas": [
        ("Tiramissu", "Mascarpone, café e cacau", 2600, [], "tiramissu"),
        ("Panna cotta", "Com calda de frutas vermelhas", 2400, [], "panna-cotta"),
    ],
    "Bebidas": [
        ("Limonada da casa", "Jarra de 500 ml, feita na hora", 1600, [FLAVOR], "limonada"),
        ("Suco de uva integral", "Garrafa de 300 ml", 1400, [], None),
        ("Água mineral com gás", "Garrafa de 500 ml", 700, [], None),
    ],
}
# Pessoas inventadas, em ruas reais de São Paulo, com numeração que não existe.
PEOPLE = {
    "Mariana": ("Mariana Albuquerque", "Consolação", "Rua Augusta", "9215", "Apto 42"),
    "Rafael": ("Rafael Nogueira", "Liberdade", "Rua da Glória", "9080", "Sala 7"),
    "Camila": ("Camila Prado", "Jardim Paulista", "Alameda Lorena", "9467", ""),
    "Otávio": ("Otávio Nunes", "Vila Mariana", "Rua Vergueiro", "9312", "Casa 2"),
    "Lívia": ("Lívia Ramos", "Paraíso", "Rua Cubatão", "9058", "Apto 101"),
}


def fake_phone(number: int, digits: int) -> str:
    """Telefone só de zeros, que não existe; os últimos algarismos distinguem as pessoas."""
    numbers = f"{number:0{digits}d}"
    return f"(00) {numbers[:-4]}-{numbers[-4:]}"


def add_restaurant(db: Session) -> None:
    db.add(
        Restaurant(
            id=1,
            name="Cantina Vale d'Oliva",
            phone=fake_phone(0, 8),
            delivery_fee_cents=FEE,
            minimum_order_cents=3500,
        )
    )


def add_hours_and_neighborhoods(db: Session) -> None:
    # Aberto o dia todo, para a demonstração funcionar a qualquer hora.
    db.add_all(OpeningHours(weekday=day, opens=0, closes=0) for day in range(7))
    db.add_all(Neighborhood(name=name, name_key=name_key(name)) for name in NEIGHBORHOODS)


def add_team(db: Session) -> None:
    password_hash = hash_password(PASSWORD)
    team = {
        login: User(name=name, login=login, role=role, password_hash=password_hash)
        for name, login, role in TEAM
    }
    db.add_all(team.values())


def add_menu(db: Session) -> None:
    groups = {}
    for name, (least, most, options) in GROUPS.items():
        groups[name] = OptionGroup(
            name=name,
            min_choices=least,
            max_choices=most,
            options=[
                Option(name=option, price_cents=price, position=position)
                for position, (option, price) in enumerate(options)
            ],
        )
    db.add_all(groups.values())
    db.flush()
    for position, (category, items) in enumerate(MENU.items()):
        rows = []
        for place, (name, description, price, item_groups, image) in enumerate(items):
            photo = None
            if image:
                photo = Photo(content_type="image/svg+xml", data=(IMAGES / f"{image}.svg").read_bytes())
                db.add(photo)
                db.flush()
            rows.append(
                Item(
                    name=name,
                    description=description,
                    price_cents=price,
                    position=place,
                    photo_id=photo and photo.id,
                    group_links=[
                        ItemOptionGroup(group_id=groups[group].id, position=order)
                        for order, group in enumerate(item_groups)
                    ],
                )
            )
        db.add(Category(name=category, position=position, items=rows))


def line(position: int, name: str, quantity: int, options: tuple = (), note: str = "") -> OrderLine:
    price = next(item[2] for items in MENU.values() for item in items if item[0] == name)
    chosen = [
        {"group": group, "name": option, "price_cents": cents}
        for group, (_, _, choices) in GROUPS.items()
        for option, cents in choices
        if option in options
    ]
    return OrderLine(
        position=position,
        name=name,
        quantity=quantity,
        unit_price_cents=price + sum(option["price_cents"] for option in chosen),
        options=chosen,
        note=note,
    )


def add_order(
    db: Session, team: dict[str, User], person: str, status: str, paid_at: datetime, *lines: tuple
) -> Order:
    name, neighborhood, street, number, complement = PEOPLE[person]
    phone = fake_phone(list(PEOPLE).index(person) + 1, 9)
    rows = [line(position, *data) for position, data in enumerate(lines)]
    subtotal = sum(row.unit_price_cents * row.quantity for row in rows)
    order = Order(
        token=secrets.token_urlsafe(24),
        request_key=secrets.token_hex(16),
        status=status,
        customer_name=name,
        customer_phone=phone,
        neighborhood=neighborhood,
        street=street,
        street_number=number,
        complement=complement,
        subtotal_cents=subtotal,
        delivery_fee_cents=FEE,
        total_cents=subtotal + FEE,
        refunded_cents=0,
        created_at=paid_at - timedelta(minutes=2),
        paid_at=paid_at,
        lines=rows,
    )
    if status != PAID:
        order.accepted_at, order.answered_by = paid_at + timedelta(minutes=1), team["lucas"]
    if status in (READY, OUT, DELIVERED):
        order.ready_at = paid_at + timedelta(minutes=20)
    if status in (OUT, DELIVERED):
        order.courier, order.out_at = team["marcos"], paid_at + timedelta(minutes=22)
    if status == DELIVERED:
        order.delivered_at = paid_at + timedelta(minutes=40)
    db.add(order)
    return order


def add_orders(db: Session) -> None:
    """Clientes e pedidos, criados ao abrir o banco pela primeira vez."""
    team = {user.login: user for user in db.scalars(select(User))}
    now = datetime.now(UTC)
    ago = lambda **age: now - timedelta(**age)  # noqa: E731
    big = "Grande, 8 fatias"
    small = "Individual, 4 fatias"

    old = add_order(db, team, "Otávio", DELIVERED, ago(days=1, hours=1), ("Margherita", 1, (big,)), ("Limonada da casa", 2, ("Limão-siciliano",)))
    add_refund(old, 1600, ago(hours=23), team["helena"], "Faltou uma limonada")
    add_order(db, team, "Camila", DELIVERED, ago(days=1), ("Nhoque gratinado", 2), ("Panna cotta", 2))
    add_order(db, team, "Lívia", DELIVERED, ago(hours=2), ("Talharim com cogumelos", 1), ("Suco de uva integral", 1))
    add_order(db, team, "Rafael", DELIVERED, ago(hours=1), ("Quatro queijos", 1, (big, "Requeijão cremoso")))

    trip = Trip(courier_id=team["marcos"].id, started_at=ago(minutes=1))
    for stop, order in enumerate(
        (
            add_order(db, team, "Mariana", OUT, ago(minutes=23), ("Lasanha à bolonhesa", 1), ("Tiramissu", 2)),
            add_order(db, team, "Camila", OUT, ago(minutes=23), ("Presunto cru e rúcula", 1, (small,))),
        )
    ):
        order.trip, order.stop = trip, stop
    add_order(db, team, "Rafael", READY, ago(minutes=21), ("Calabresa artesanal", 1, (big,), "Sem cebola, por favor"), ("Água mineral com gás", 2))
    add_order(db, team, "Lívia", PREPARING, ago(minutes=6), ("Bruschetta de tomate", 1), ("Margherita", 1, (small, "Rúcula fresca")))
    add_order(db, team, "Otávio", PAID, now, ("Nhoque gratinado", 1), ("Limonada da casa", 1, ("Limão-siciliano com hortelã",)))


def fill(sessions: sessionmaker[Session]) -> None:
    create_tables(sessions)
    with sessions.begin() as db:
        # A linha do restaurante, criada vazia por create_tables, só entra na primeira execução.
        db.execute(delete(Restaurant))
        add_hours_and_neighborhoods(db)
        add_team(db)
        add_menu(db)


def save_test_data(target: Path = TEST_DATA) -> None:
    """Refaz o arquivo do repositório. Rode depois de mudar os modelos ou os dados acima."""
    with TemporaryDirectory() as folder:
        path = Path(folder) / "demo.sqlite3"
        sessions = session_factory(f"sqlite:///{path}")
        fill(sessions)
        sessions.kw["bind"].dispose()
        with closing(sqlite3.connect(path, isolation_level=None)) as db:
            # Um arquivo só, sem os auxiliares -wal e -shm.
            db.execute("PRAGMA journal_mode = DELETE")
            db.execute("VACUUM")
        shutil.copyfile(path, target)


def prepare(database: Path, reset: bool = False) -> sessionmaker[Session]:
    """Abre o banco da demonstração. Na primeira vez, copia o que vem no repositório."""
    database.parent.mkdir(parents=True, exist_ok=True)
    if reset:
        for suffix in ("", "-wal", "-shm"):
            database.with_name(database.name + suffix).unlink(missing_ok=True)
    new = not database.exists()
    if new:
        shutil.copyfile(TEST_DATA, database)
    sessions = session_factory(f"sqlite:///{database}")
    if new:
        # Se algo falhar no meio, a próxima vez não encontra um banco incompleto.
        try:
            with sessions.begin() as db:
                add_restaurant(db)
                add_orders(db)
        except BaseException:
            sessions.kw["bind"].dispose()
            database.unlink(missing_ok=True)
            raise
    return sessions


def main() -> None:
    parser = argparse.ArgumentParser(description="Demonstração do menu-flow, sem internet.")
    parser.add_argument("--reset", action="store_true", help="volta aos dados de teste originais")
    parser.add_argument(
        "--save-test-data", action="store_true", help="refaz o arquivo de dados do repositório"
    )
    parser.add_argument("--host", default="127.0.0.1", help="0.0.0.0 aceita celulares da mesma rede")
    parser.add_argument("--port", type=int, default=8000)
    options = parser.parse_args()
    if options.save_test_data:
        save_test_data()
        print(f"Dados de teste gravados em {TEST_DATA}")
        return

    sessions = prepare(DATABASE, options.reset)
    with sessions() as db:
        token = db.scalar(select(Order.token).where(Order.status == OUT).order_by(Order.stop))
    site = f"http://localhost:{options.port}"
    print(f"\nCardápio:    {site}")
    print(f"Painel:      {site}/#/painel      (helena ou lucas)")
    print(f"Entregador:  {site}/entregador/   (marcos ou rita)")
    if token:
        print(f"Pedido na rua, com mapa: {site}/#/pedido/{token}")
    print(f"Senha de todos: {PASSWORD}\n")

    sessions.kw["bind"].dispose()

    os.environ["MENU_FLOW_OFFLINE"] = "1"
    uvicorn.run("app.main:app", host=options.host, port=options.port)


if __name__ == "__main__":
    main()
