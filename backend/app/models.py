"""Tabelas do produto. Valores em dinheiro são inteiros, em centavos."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    MetaData,
    String,
    TypeDecorator,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, deferred, mapped_column, relationship

OWNER = "owner"
ATTENDANT = "attendant"
COURIER = "courier"  # só entra no aplicativo, nunca no painel


class UtcDateTime(TypeDecorator):
    """Data com fuso. O SQLite não guarda o fuso, então lá tudo fica em UTC."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is not None and dialect.name == "sqlite":
            return value.astimezone(UTC).replace(tzinfo=None)
        return value

    def process_result_value(self, value, dialect):
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('owner', 'attendant', 'courier')", name="role"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    login: Mapped[str] = mapped_column(String(40), unique=True)
    role: Mapped[str] = mapped_column(String(20))
    password_hash: Mapped[str] = mapped_column(String(200))
    active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, server_default=func.now())


class LoginSession(Base):
    __tablename__ = "login_sessions"

    # Guarda só o resumo do token: quem ler o banco não consegue usar a sessão.
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime)
    user: Mapped[User] = relationship()


class Restaurant(Base):
    """Linha única: o sistema atende um só restaurante."""

    __tablename__ = "restaurant"
    __table_args__ = (
        CheckConstraint("id = 1", name="single_row"),
        CheckConstraint("delivery_fee_cents >= 0", name="delivery_fee"),
        CheckConstraint("minimum_order_cents >= 0", name="minimum_order"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False, default=1)
    name: Mapped[str] = mapped_column(String(80), default="")
    phone: Mapped[str] = mapped_column(String(20), default="")
    timezone: Mapped[str] = mapped_column(String(40), default="America/Sao_Paulo")
    # Nulo enquanto o dono não define; zero significa entrega grátis.
    delivery_fee_cents: Mapped[int | None]
    minimum_order_cents: Mapped[int] = mapped_column(default=0)
    paused: Mapped[bool] = mapped_column(default=False)


class OpeningHours(Base):
    """Período de funcionamento, em minutos desde a meia-noite.

    Se o fechamento não vier depois da abertura, ele cai no dia seguinte.
    """

    __tablename__ = "opening_hours"
    __table_args__ = (
        CheckConstraint("weekday BETWEEN 0 AND 6", name="weekday"),
        CheckConstraint("opens BETWEEN 0 AND 1439", name="opens"),
        CheckConstraint("closes BETWEEN 0 AND 1439", name="closes"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    weekday: Mapped[int]  # 0 = segunda-feira
    opens: Mapped[int]
    closes: Mapped[int]


class Neighborhood(Base):
    __tablename__ = "neighborhoods"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    # Nome sem acentos nem maiúsculas, para não cadastrar o mesmo bairro duas vezes.
    name_key: Mapped[str] = mapped_column(String(200), unique=True)


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    position: Mapped[int]
    items: Mapped[list["Item"]] = relationship(
        order_by="Item.position, Item.id", back_populates="category"
    )


class ItemOptionGroup(Base):
    __tablename__ = "item_option_groups"

    item_id: Mapped[int] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE"), primary_key=True
    )
    group_id: Mapped[int] = mapped_column(
        ForeignKey("option_groups.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    position: Mapped[int]


class Item(Base):
    __tablename__ = "items"
    __table_args__ = (CheckConstraint("price_cents >= 0", name="price"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(String(500), default="")
    price_cents: Mapped[int]
    visible: Mapped[bool] = mapped_column(default=True)
    sold_out: Mapped[bool] = mapped_column(default=False)
    position: Mapped[int]
    photo_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("photos.id", ondelete="SET NULL")
    )
    category: Mapped[Category] = relationship(back_populates="items")
    group_links: Mapped[list[ItemOptionGroup]] = relationship(
        order_by=ItemOptionGroup.position, cascade="all, delete-orphan", passive_deletes=True
    )


class Photo(Base):
    __tablename__ = "photos"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    content_type: Mapped[str] = mapped_column(String(20))
    data: Mapped[bytes] = deferred(mapped_column(LargeBinary, nullable=False))


class OptionGroup(Base):
    """Grupo de opções, como "Tamanho" ou "Adicionais". Pode servir a vários itens."""

    __tablename__ = "option_groups"
    __table_args__ = (
        CheckConstraint("min_choices >= 0 AND max_choices >= 1", name="choices"),
        CheckConstraint("min_choices <= max_choices", name="choices_order"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    min_choices: Mapped[int]
    max_choices: Mapped[int]
    options: Mapped[list["Option"]] = relationship(
        order_by="Option.position", cascade="all, delete-orphan", passive_deletes=True
    )


class Option(Base):
    __tablename__ = "options"
    __table_args__ = (CheckConstraint("price_cents >= 0", name="price"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(
        ForeignKey("option_groups.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(80))
    price_cents: Mapped[int] = mapped_column(default=0)  # somado ao preço do item
    sold_out: Mapped[bool] = mapped_column(default=False)
    position: Mapped[int]


# Situações do pedido
AWAITING_PAYMENT = "awaiting_payment"
PAID = "paid"  # esperando o aceite do restaurante
PREPARING = "preparing"
READY = "ready"
OUT = "out"  # com o entregador, em uma saída
DELIVERED = "delivered"
CANCELED = "canceled"


class Trip(Base):
    """Saída de um entregador, com um ou mais pedidos. Termina na última parada."""

    __tablename__ = "trips"
    __table_args__ = (
        Index(
            "uq_trips_open",
            "courier_id",
            unique=True,
            postgresql_where=text("ended_at IS NULL"),
            sqlite_where=text("ended_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    courier_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    started_at: Mapped[datetime] = mapped_column(UtcDateTime)
    ended_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    # Só a última posição, apagada no fim da saída: é dado pessoal do entregador.
    lat: Mapped[float | None]
    lng: Mapped[float | None]
    accuracy: Mapped[float | None]
    fix_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


class Order(Base):
    """Guarda cópias de nomes e preços: mudar o cardápio não altera pedidos antigos."""

    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('awaiting_payment', 'paid', 'preparing', 'ready', 'out', 'delivered',"
            " 'canceled')",
            name="status",
        ),
        CheckConstraint(
            "(status = 'canceled') = (cancel_reason IS NOT NULL)"
            " AND (status = 'canceled') = (canceled_at IS NOT NULL)",
            name="cancel",
        ),
        CheckConstraint(
            "status <> 'out' OR (courier_id IS NOT NULL AND trip_id IS NOT NULL"
            " AND stop IS NOT NULL)",
            name="out",
        ),
        CheckConstraint("total_cents = subtotal_cents + delivery_fee_cents", name="total"),
        CheckConstraint("refunded_cents BETWEEN 0 AND total_cents", name="refunded"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # Faz parte do link do cliente: quem o tem vê o pedido.
    token: Mapped[str] = mapped_column(String(64), unique=True)
    # Criada pelo navegador: reenviar o mesmo pedido não o duplica.
    request_key: Mapped[str] = mapped_column(String(64), unique=True)
    status: Mapped[str] = mapped_column(String(20), default=AWAITING_PAYMENT, index=True)

    customer_name: Mapped[str] = mapped_column(String(80))
    customer_phone: Mapped[str] = mapped_column(String(20))
    neighborhood: Mapped[str] = mapped_column(String(80))
    street: Mapped[str] = mapped_column(String(120))
    street_number: Mapped[str] = mapped_column(String(20))
    complement: Mapped[str] = mapped_column(String(120))

    subtotal_cents: Mapped[int]
    delivery_fee_cents: Mapped[int]
    total_cents: Mapped[int]
    refunded_cents: Mapped[int] = mapped_column(default=0)

    created_at: Mapped[datetime] = mapped_column(UtcDateTime)
    paid_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    accepted_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    ready_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    out_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    delivered_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    canceled_at: Mapped[datetime | None] = mapped_column(UtcDateTime)

    cancel_reason: Mapped[str | None] = mapped_column(String(20))
    refusal_note: Mapped[str] = mapped_column(String(200), default="")
    # Quem aceitou ou recusou.
    answered_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    answered_by: Mapped[User | None] = relationship(foreign_keys=answered_by_id)

    courier_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    courier: Mapped[User | None] = relationship(foreign_keys=courier_id)
    trip_id: Mapped[int | None] = mapped_column(ForeignKey("trips.id"), index=True)
    trip: Mapped[Trip | None] = relationship()
    stop: Mapped[int | None]  # ordem na saída, definida pelo entregador
    # Motivo da última entrega não realizada; some quando o pedido sai de novo.
    delivery_problem: Mapped[str] = mapped_column(String(200), default="")
    lines: Mapped[list["OrderLine"]] = relationship(
        order_by="OrderLine.position", cascade="all, delete-orphan", passive_deletes=True
    )
    refunds: Mapped[list["Refund"]] = relationship(
        order_by="Refund.id", cascade="all, delete-orphan", passive_deletes=True
    )


class Refund(Base):
    """Cada devolução do Pix. A soma de um pedido é Order.refunded_cents."""

    __tablename__ = "refunds"
    __table_args__ = (CheckConstraint("amount_cents > 0", name="amount"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    amount_cents: Mapped[int]
    reason: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime)
    # Vazio no estorno automático: cancelamento do cliente ou prazo vencido.
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    user: Mapped[User | None] = relationship()


class OrderLine(Base):
    __tablename__ = "order_lines"
    __table_args__ = (CheckConstraint("quantity >= 1", name="quantity"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    position: Mapped[int]
    name: Mapped[str] = mapped_column(String(80))
    quantity: Mapped[int]
    unit_price_cents: Mapped[int]  # já com as opções
    # [{"group": "Tamanho", "name": "Grande", "price_cents": 1500}]
    options: Mapped[list[dict]] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))
    note: Mapped[str] = mapped_column(String(200))
