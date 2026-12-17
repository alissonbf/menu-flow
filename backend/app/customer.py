"""Cardápio público e pedido do cliente, sem cadastro."""

import secrets
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from . import delivery, orders
from .common import BodyId, Db, Name, text
from .models import (
    AWAITING_PAYMENT,
    OUT,
    PAID,
    READY,
    Category,
    Item,
    Neighborhood,
    Option,
    OptionGroup,
    Order,
    OrderLine,
)
from .restaurant import PaymentAvailable, Phone, restaurant_out

ORDERS_PER_ADDRESS = 20
MAX_TOTAL_CENTS = 1_000_000

router = APIRouter(prefix="/api")

Token = Annotated[str, Path(pattern=r"^[A-Za-z0-9_-]{20,64}$")]


class LineIn(BaseModel):
    item_id: BodyId
    quantity: Annotated[int, Field(strict=True, ge=1, le=50)]
    option_ids: list[BodyId] = Field(max_length=200)
    note: text(200) = ""


class OrderIn(BaseModel):
    request_key: str = Field(pattern=r"^[0-9a-f]{32}$")
    customer_name: Name
    customer_phone: Phone
    neighborhood_id: BodyId
    street: text(120, min_length=1)
    street_number: text(20, min_length=1)
    complement: text(120) = ""
    lines: list[LineIn] = Field(min_length=1, max_length=50)
    # O total que o cliente viu: se o preço mudou, ele precisa conferir de novo.
    expected_total_cents: int


def load_groups(db: Session) -> dict[int, OptionGroup]:
    groups = db.scalars(select(OptionGroup).options(selectinload(OptionGroup.options)))
    return {group.id: group for group in groups}


def is_available(item: Item, groups: list[OptionGroup]) -> bool:
    """Um item também esgota se faltam opções em um grupo obrigatório."""
    return not item.sold_out and all(
        sum(not option.sold_out for option in group.options) >= group.min_choices
        for group in groups
    )


@router.get("/menu")
def get_menu(db: Db, has_payment: PaymentAvailable):
    restaurant = restaurant_out(db, has_payment)
    groups = load_groups(db)
    categories = db.scalars(
        select(Category)
        .options(selectinload(Category.items).selectinload(Item.group_links))
        .order_by(Category.position, Category.id)
    )
    fields = (
        "name",
        "phone",
        "status",
        "next_opening",
        "delivery_fee_cents",
        "minimum_order_cents",
        "neighborhoods",
    )
    menu = []
    for category in categories:
        items = [
            {
                "id": item.id,
                "name": item.name,
                "description": item.description,
                "price_cents": item.price_cents,
                "photo_url": f"/api/photos/{item.photo_id}" if item.photo_id else None,
                "available": is_available(item, [groups[link.group_id] for link in item.group_links]),
                "group_ids": [link.group_id for link in item.group_links],
            }
            for item in category.items
            if item.visible
        ]
        if items:
            menu.append({"id": category.id, "name": category.name, "items": items})
    used = {id for category in menu for item in category["items"] for id in item["group_ids"]}
    return {
        "restaurant": {field: restaurant[field] for field in fields},
        "categories": menu,
        "groups": [
            {
                "id": group.id,
                "name": group.name,
                "min_choices": group.min_choices,
                "max_choices": group.max_choices,
                "options": [
                    {
                        "id": option.id,
                        "name": option.name,
                        "price_cents": option.price_cents,
                        "available": not option.sold_out,
                    }
                    for option in group.options
                ],
            }
            for group in groups.values()
            if group.id in used
        ],
    }


def build_line(position: int, line: LineIn, item: Item | None, groups: dict) -> OrderLine:
    """Confere a linha com o cardápio atual e calcula o preço no servidor."""
    if item is None or not item.visible:
        raise HTTPException(409, "Um item do carrinho saiu do cardápio. Confira o carrinho.")
    item_groups = [groups[link.group_id] for link in item.group_links]
    if not is_available(item, item_groups):
        raise HTTPException(409, f"{item.name} esgotou. Confira o carrinho.")

    chosen: list[tuple[OptionGroup, Option]] = []
    wanted = set(line.option_ids)
    for group in item_groups:
        picked = [option for option in group.options if option.id in wanted]
        if not group.min_choices <= len(picked) <= group.max_choices:
            raise HTTPException(409, f"Confira as opções de {item.name}: {group.name}.")
        chosen += [(group, option) for option in picked]
    if len(chosen) != len(line.option_ids):
        raise HTTPException(409, f"Uma opção de {item.name} mudou. Escolha de novo.")
    for _, option in chosen:
        if option.sold_out:
            raise HTTPException(409, f"{option.name} esgotou. Confira as opções de {item.name}.")

    return OrderLine(
        position=position,
        name=item.name,
        quantity=line.quantity,
        unit_price_cents=item.price_cents + sum(option.price_cents for _, option in chosen),
        options=[
            {"group": group.name, "name": option.name, "price_cents": option.price_cents}
            for group, option in chosen
        ],
        note=line.note,
    )


def find_by_key(db: Session, key: str) -> str | None:
    return db.scalar(select(Order.token).where(Order.request_key == key))


@router.post("/orders", status_code=201)
def create_order(body: OrderIn, request: Request, db: Db, has_payment: PaymentAvailable):
    if token := find_by_key(db, body.request_key):
        return {"token": token}
    address = request.client.host if request.client else ""
    if not request.app.state.attempts.allow({("order", address): ORDERS_PER_ADDRESS}):
        raise HTTPException(429, "Muitos pedidos seguidos. Espere alguns minutos.")

    restaurant = restaurant_out(db, has_payment)
    if restaurant["status"] != "open":
        raise HTTPException(409, "O restaurante não está recebendo pedidos agora.")
    neighborhood = db.get(Neighborhood, body.neighborhood_id)
    if neighborhood is None:
        raise HTTPException(409, "O restaurante deixou de entregar nesse bairro.")

    items = {
        item.id: item
        for item in db.scalars(
            select(Item)
            .where(Item.id.in_({line.item_id for line in body.lines}))
            .options(selectinload(Item.group_links))
        )
    }
    groups = load_groups(db)
    lines = [
        build_line(position, line, items.get(line.item_id), groups)
        for position, line in enumerate(body.lines)
    ]
    subtotal = sum(line.unit_price_cents * line.quantity for line in lines)
    fee = restaurant["delivery_fee_cents"]
    if subtotal + fee != body.expected_total_cents:
        raise HTTPException(409, "Os preços mudaram. Confira o novo total antes de continuar.")
    if subtotal < restaurant["minimum_order_cents"]:
        raise HTTPException(409, "O pedido está abaixo do valor mínimo.")
    if subtotal + fee > MAX_TOTAL_CENTS:
        raise HTTPException(409, "O valor é alto demais para o site. Ligue para o restaurante.")

    order = Order(
        token=secrets.token_urlsafe(24),
        request_key=body.request_key,
        status=AWAITING_PAYMENT,
        customer_name=body.customer_name,
        customer_phone=body.customer_phone,
        neighborhood=neighborhood.name,
        street=body.street,
        street_number=body.street_number,
        complement=body.complement,
        subtotal_cents=subtotal,
        delivery_fee_cents=fee,
        total_cents=subtotal + fee,
        created_at=datetime.now(UTC),
        lines=lines,
    )
    token = order.token
    db.add(order)
    try:
        db.commit()
    except IntegrityError:
        # O mesmo pedido chegou duas vezes ao mesmo tempo.
        db.rollback()
        token = find_by_key(db, body.request_key)
        if token is None:
            raise
    return {"token": token}


def delivery_out(db: Session, order: Order) -> dict | None:
    """Só durante a saída, e sem nada que identifique os outros clientes."""
    if order.status != OUT:
        return None
    before = select(func.count()).where(
        Order.trip_id == order.trip_id, Order.status == OUT, Order.stop < order.stop
    )
    return {
        "courier": order.courier.name.split()[0],
        "stops_before": db.scalar(before),
        "position": delivery.position_out(order.trip),
    }


def customer_view(db: Session, order: Order, simulated: bool) -> dict:
    restaurant = restaurant_out(db, simulated)
    return orders.order_out(order) | {
        "restaurant": {"name": restaurant["name"], "phone": restaurant["phone"]},
        "delivery": delivery_out(db, order),
        # O motivo fica entre o entregador e o restaurante.
        "delivery_failed": order.status == READY and bool(order.delivery_problem),
        "can_simulate_payment": simulated and order.status == AWAITING_PAYMENT,
    }


@router.get("/orders/{token}")
def get_order(token: Token, db: Db, simulated: PaymentAvailable):
    alive = datetime.now(UTC) - orders.LINK_LIFETIME
    order = db.scalar(
        select(Order)
        .where(
            Order.token == token,
            or_(Order.delivered_at.is_(None), Order.delivered_at > alive),
            or_(Order.canceled_at.is_(None), Order.canceled_at > alive),
        )
        .options(selectinload(Order.lines))
        .with_for_update()
    )
    if order is None:
        raise HTTPException(404, "Pedido não encontrado. O link pode ter expirado.")
    orders.settle(order, datetime.now(UTC))
    db.commit()
    return customer_view(db, order, simulated)


@router.post("/orders/{token}/simulated-payment")
def simulate_payment(token: Token, db: Db, simulated: PaymentAvailable):
    if not simulated:
        raise HTTPException(404, "Pagamento simulado desligado.")
    order = orders.change(db, Order.token == token, (AWAITING_PAYMENT,), orders.pay)
    return customer_view(db, order, simulated)


@router.post("/orders/{token}/cancel")
def cancel_order(token: Token, db: Db, simulated: PaymentAvailable):
    status = db.scalar(select(Order.status).where(Order.token == token))
    expected = AWAITING_PAYMENT if status == AWAITING_PAYMENT else PAID
    order = orders.change(
        db,
        Order.token == token,
        (expected,),
        lambda order, now: orders.cancel(order, orders.BY_CUSTOMER, now),
    )
    return customer_view(db, order, simulated)
