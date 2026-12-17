"""Cardápio: categorias, itens, fotos e grupos de opções."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, selectinload

from ..models import Category, Item, ItemOptionGroup, Option, OptionGroup, Photo
from ..common import (
    BodyId,
    Cents,
    CurrentUser,
    Db,
    Id,
    Name,
    OwnerOnly,
    apply_order,
    get_or_404,
    text,
)

MAX_PHOTO_BYTES = 1_000_000

router = APIRouter()
public_router = APIRouter()


class CategoryIn(BaseModel):
    name: Name


class Order(BaseModel):
    ids: list[BodyId] = Field(max_length=500)


class ItemIn(BaseModel):
    category_id: BodyId
    name: Name
    description: text(500) = ""
    price_cents: Cents
    visible: bool
    group_ids: list[BodyId] = Field(max_length=20)

    @model_validator(mode="after")
    def check_groups(self):
        if len(set(self.group_ids)) != len(self.group_ids):
            raise ValueError("Grupo de opções repetido.")
        return self


class SoldOut(BaseModel):
    sold_out: bool


class OptionIn(BaseModel):
    id: BodyId | None = None
    name: Name
    price_cents: Cents


class GroupIn(BaseModel):
    name: Name
    min_choices: Annotated[int, Field(ge=0, le=50)]
    max_choices: Annotated[int, Field(ge=1, le=50)]
    options: list[OptionIn] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def check_choices(self):
        if self.min_choices > self.max_choices:
            raise ValueError("O mínimo de escolhas não pode passar do máximo.")
        if self.max_choices > len(self.options):
            raise ValueError("O máximo de escolhas não pode passar do número de opções.")
        names = [option.name.casefold() for option in self.options]
        if len(set(names)) != len(names):
            raise ValueError("Há opções com o mesmo nome.")
        return self


def menu_out(db: Session) -> dict:
    categories = db.scalars(
        select(Category)
        .options(selectinload(Category.items).selectinload(Item.group_links))
        .order_by(Category.position, Category.id)
    )
    groups = db.scalars(
        select(OptionGroup)
        .options(selectinload(OptionGroup.options))
        .order_by(func.lower(OptionGroup.name), OptionGroup.id)
    )
    return {
        "categories": [
            {
                "id": category.id,
                "name": category.name,
                "items": [
                    {
                        "id": item.id,
                        "category_id": item.category_id,
                        "name": item.name,
                        "description": item.description,
                        "price_cents": item.price_cents,
                        "visible": item.visible,
                        "sold_out": item.sold_out,
                        "photo_url": f"/api/photos/{item.photo_id}" if item.photo_id else None,
                        "group_ids": [link.group_id for link in item.group_links],
                    }
                    for item in category.items
                ],
            }
            for category in categories
        ],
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
                        "sold_out": option.sold_out,
                    }
                    for option in group.options
                ],
            }
            for group in groups
        ],
    }


@router.get("/menu")
def get_menu(_: CurrentUser, db: Db):
    return menu_out(db)


# Categorias


@router.post("/menu/categories", status_code=201, dependencies=[OwnerOnly])
def add_category(body: CategoryIn, db: Db):
    last = db.scalar(select(func.max(Category.position)))
    category = Category(name=body.name, position=0 if last is None else last + 1)
    db.add(category)
    db.commit()
    return {"id": category.id}


@router.put("/menu/categories/order", status_code=204, dependencies=[OwnerOnly])
def order_categories(body: Order, db: Db):
    apply_order(db.scalars(select(Category)).all(), body.ids)
    db.commit()
    return Response(status_code=204)


@router.put("/menu/categories/{id}", status_code=204, dependencies=[OwnerOnly])
def change_category(id: Id, body: CategoryIn, db: Db):
    get_or_404(db, Category, id).name = body.name
    db.commit()
    return Response(status_code=204)


@router.delete("/menu/categories/{id}", status_code=204, dependencies=[OwnerOnly])
def remove_category(id: Id, db: Db):
    category = get_or_404(db, Category, id, lock=True)
    if db.scalar(select(Item.id).where(Item.category_id == id).limit(1)):
        raise HTTPException(409, "A categoria ainda tem itens. Mova ou exclua os itens antes.")
    db.delete(category)
    db.commit()
    return Response(status_code=204)


@router.put("/menu/categories/{id}/order", status_code=204, dependencies=[OwnerOnly])
def order_items(id: Id, body: Order, db: Db):
    apply_order(db.scalars(select(Item).where(Item.category_id == id)).all(), body.ids)
    db.commit()
    return Response(status_code=204)


# Itens


def next_item_position(db: Session, category_id: int) -> int:
    last = db.scalar(select(func.max(Item.position)).where(Item.category_id == category_id))
    return 0 if last is None else last + 1


def save_item(db: Session, item: Item, body: ItemIn) -> None:
    get_or_404(db, Category, body.category_id, lock=True)
    found = db.scalars(select(OptionGroup.id).where(OptionGroup.id.in_(body.group_ids))).all()
    if len(found) != len(body.group_ids):
        raise HTTPException(409, "Um grupo de opções foi excluído. Atualize a página.")
    if item.category_id != body.category_id:
        item.position = next_item_position(db, body.category_id)
    for field in ("category_id", "name", "description", "price_cents", "visible"):
        setattr(item, field, getattr(body, field))
    links = {link.group_id: link for link in item.group_links}
    item.group_links = [links.get(id) or ItemOptionGroup(group_id=id) for id in body.group_ids]
    for position, link in enumerate(item.group_links):
        link.position = position


@router.post("/menu/items", status_code=201, dependencies=[OwnerOnly])
def add_item(body: ItemIn, db: Db):
    item = Item(sold_out=False)
    with db.no_autoflush:
        save_item(db, item, body)
    db.add(item)
    db.commit()
    return {"id": item.id}


@router.put("/menu/items/{id}", status_code=204, dependencies=[OwnerOnly])
def change_item(id: Id, body: ItemIn, db: Db):
    save_item(db, get_or_404(db, Item, id, lock=True), body)
    db.commit()
    return Response(status_code=204)


@router.delete("/menu/items/{id}", status_code=204, dependencies=[OwnerOnly])
def remove_item(id: Id, db: Db):
    item = get_or_404(db, Item, id, lock=True)
    photo_id = item.photo_id
    db.delete(item)
    db.flush()
    remove_photo_data(db, photo_id)
    db.commit()
    return Response(status_code=204)


@router.put("/menu/items/{id}/sold-out", status_code=204)
def mark_item_sold_out(id: Id, body: SoldOut, _: CurrentUser, db: Db):
    get_or_404(db, Item, id).sold_out = body.sold_out
    db.commit()
    return Response(status_code=204)


# Fotos


def photo_type(data: bytes) -> str | None:
    """Confere o conteúdo do arquivo, sem confiar no tipo informado pelo navegador."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def remove_photo_data(db: Session, photo_id: uuid.UUID | None) -> None:
    if photo_id:
        db.execute(delete(Photo).where(Photo.id == photo_id))


async def read_photo(request: Request) -> bytes:
    data = b""
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_PHOTO_BYTES:
            raise HTTPException(413, "A foto passa de 1 MB.")
    return data


@router.put("/menu/items/{id}/photo", dependencies=[OwnerOnly])
def change_photo(id: Id, data: Annotated[bytes, Depends(read_photo)], db: Db):
    content_type = photo_type(data)
    if content_type is None:
        raise HTTPException(415, "Envie uma foto em JPEG, PNG ou WebP.")
    item = get_or_404(db, Item, id, lock=True)
    previous = item.photo_id
    photo = Photo(id=uuid.uuid4(), content_type=content_type, data=data)
    db.add(photo)
    db.flush()
    item.photo_id = photo.id
    db.flush()
    remove_photo_data(db, previous)
    db.commit()
    return {"photo_url": f"/api/photos/{photo.id}"}


@router.delete("/menu/items/{id}/photo", status_code=204, dependencies=[OwnerOnly])
def remove_photo(id: Id, db: Db):
    item = get_or_404(db, Item, id, lock=True)
    previous, item.photo_id = item.photo_id, None
    db.flush()
    remove_photo_data(db, previous)
    db.commit()
    return Response(status_code=204)


@public_router.get("/api/photos/{id}")
def get_photo(id: uuid.UUID, db: Db):
    photo = get_or_404(db, Photo, id)
    return Response(
        photo.data,
        media_type=photo.content_type,
        headers={
            # Trocar a foto muda o endereço, então o navegador pode guardar para sempre.
            "Cache-Control": "public, max-age=31536000, immutable",
            "X-Content-Type-Options": "nosniff",
        },
    )


# Grupos de opções


def save_group(group: OptionGroup, body: GroupIn) -> None:
    group.name, group.min_choices, group.max_choices = body.name, body.min_choices, body.max_choices
    current = {option.id: option for option in group.options}
    options = []
    for position, data in enumerate(body.options):
        option = Option(sold_out=False) if data.id is None else current.pop(data.id, None)
        if option is None:
            raise HTTPException(409, "Uma opção foi excluída. Atualize a página.")
        option.name, option.price_cents, option.position = data.name, data.price_cents, position
        options.append(option)
    group.options = options


@router.post("/menu/groups", status_code=201, dependencies=[OwnerOnly])
def add_group(body: GroupIn, db: Db):
    group = OptionGroup()
    save_group(group, body)
    db.add(group)
    db.commit()
    return {"id": group.id}


@router.put("/menu/groups/{id}", status_code=204, dependencies=[OwnerOnly])
def change_group(id: Id, body: GroupIn, db: Db):
    save_group(get_or_404(db, OptionGroup, id, lock=True), body)
    db.commit()
    return Response(status_code=204)


@router.delete("/menu/groups/{id}", status_code=204, dependencies=[OwnerOnly])
def remove_group(id: Id, db: Db):
    db.delete(get_or_404(db, OptionGroup, id, lock=True))
    db.commit()
    return Response(status_code=204)


@router.put("/menu/options/{id}/sold-out", status_code=204)
def mark_option_sold_out(id: Id, body: SoldOut, _: CurrentUser, db: Db):
    get_or_404(db, Option, id).sold_out = body.sold_out
    db.commit()
    return Response(status_code=204)
