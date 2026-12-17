import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.models import Photo

MENU = "/api/panel/menu"
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 50


def add_category(client, name="Pizzas"):
    return client.post(f"{MENU}/categories", json={"name": name}).json()["id"]


def item_body(category, **extra):
    body = {"category_id": category, "name": "Margherita", "price_cents": 4000, "visible": True}
    return body | {"group_ids": []} | extra


def add_item(client, category, **extra):
    response = client.post(f"{MENU}/items", json=item_body(category, **extra))
    assert response.status_code == 201, response.text
    return response.json()["id"]


def group_body(**extra):
    options = [{"name": "Média", "price_cents": 0}, {"name": "Grande", "price_cents": 1500}]
    return {"name": "Tamanho", "min_choices": 1, "max_choices": 1, "options": options} | extra


def add_group(client, **extra):
    response = client.post(f"{MENU}/groups", json=group_body(**extra))
    assert response.status_code == 201, response.text
    return response.json()["id"]


def menu(client):
    return client.get(MENU).json()


def test_item_keeps_the_order_of_its_groups(owner):
    size, extras = add_group(owner), add_group(owner, name="Adicionais", min_choices=0)
    category = add_category(owner)
    id = add_item(owner, category, group_ids=[size, extras])
    assert menu(owner)["categories"][0]["items"][0]["group_ids"] == [size, extras]

    change = item_body(category, name="Calabresa", group_ids=[extras, size])
    assert owner.put(f"{MENU}/items/{id}", json=change).status_code == 204
    item = menu(owner)["categories"][0]["items"][0]
    assert (item["name"], item["group_ids"]) == ("Calabresa", [extras, size])

    owner.put(f"{MENU}/items/{id}", json=item_body(category, group_ids=[size]))
    assert menu(owner)["categories"][0]["items"][0]["group_ids"] == [size]


def test_group_change_keeps_option_ids_and_sold_out(owner, attendant):
    group = add_group(owner)
    medium, large = (option["id"] for option in menu(owner)["groups"][0]["options"])
    url = f"{MENU}/options/{large}/sold-out"
    assert attendant.put(url, json={"sold_out": True}).status_code == 204

    options = [
        {"id": large, "name": "Grande", "price_cents": 1800},
        {"name": "Família", "price_cents": 2500},
    ]
    assert owner.put(f"{MENU}/groups/{group}", json=group_body(options=options)).status_code == 204
    saved = menu(owner)["groups"][0]["options"]
    assert [option["name"] for option in saved] == ["Grande", "Família"]
    assert saved[0] == {"id": large, "name": "Grande", "price_cents": 1800, "sold_out": True}
    assert medium not in {option["id"] for option in saved}


def test_group_cannot_take_options_from_another(owner):
    add_group(owner)
    stolen = menu(owner)["groups"][0]["options"][0]["id"]
    other = add_group(owner, name="Borda")
    options = [{"id": stolen, "name": "Média", "price_cents": 0}]
    assert owner.put(f"{MENU}/groups/{other}", json=group_body(options=options)).status_code == 409


@pytest.mark.parametrize(
    "wrong",
    [
        {"min_choices": 2},
        {"max_choices": 3},
        {"options": []},
        {"options": [{"name": "A", "price_cents": 0}, {"name": "a", "price_cents": 0}]},
        {"options": [{"name": "A", "price_cents": -1}]},
    ],
)
def test_invalid_group_is_refused(owner, wrong):
    assert owner.post(f"{MENU}/groups", json=group_body(**wrong)).status_code == 422


def test_removing_group_keeps_the_item(owner):
    group = add_group(owner)
    add_item(owner, add_category(owner), group_ids=[group])
    assert owner.delete(f"{MENU}/groups/{group}").status_code == 204
    assert menu(owner)["categories"][0]["items"][0]["group_ids"] == []


def test_item_with_missing_category_or_group_is_refused(owner):
    category = add_category(owner)
    assert owner.post(f"{MENU}/items", json=item_body(999)).status_code == 404
    assert owner.post(f"{MENU}/items", json=item_body(category, group_ids=[999])).status_code == 409
    assert menu(owner)["categories"][0]["items"] == []


def test_category_with_items_cannot_be_removed(owner):
    category = add_category(owner)
    item = add_item(owner, category)
    assert owner.delete(f"{MENU}/categories/{category}").status_code == 409
    owner.delete(f"{MENU}/items/{item}")
    assert owner.delete(f"{MENU}/categories/{category}").status_code == 204


def test_order_of_categories_and_items(owner):
    first, second = add_category(owner, "A"), add_category(owner, "B")
    url = f"{MENU}/categories/order"
    assert owner.put(url, json={"ids": [second, first]}).status_code == 204
    assert [c["id"] for c in menu(owner)["categories"]] == [second, first]
    assert owner.put(url, json={"ids": [second]}).status_code == 409
    assert owner.put(url, json={"ids": [second, second]}).status_code == 409

    items = [add_item(owner, first), add_item(owner, first)]
    owner.put(f"{MENU}/categories/{first}/order", json={"ids": items[::-1]})
    assert [i["id"] for i in menu(owner)["categories"][1]["items"]] == items[::-1]


def test_moved_item_goes_to_the_end_of_the_category(owner):
    first, second = add_category(owner, "A"), add_category(owner, "B")
    moved = add_item(owner, first)
    existing = add_item(owner, second)
    owner.put(f"{MENU}/items/{moved}", json=item_body(second))
    assert [i["id"] for i in menu(owner)["categories"][1]["items"]] == [existing, moved]


def test_photo_is_public_and_old_one_is_deleted(app, owner, db):
    url = f"{MENU}/items/{add_item(owner, add_category(owner))}"
    first = owner.put(f"{url}/photo", content=PNG).json()["photo_url"]
    photo = TestClient(app).get(first)
    assert photo.content == PNG
    assert photo.headers["content-type"] == "image/png"
    assert photo.headers["x-content-type-options"] == "nosniff"

    second = owner.put(f"{url}/photo", content=PNG).json()["photo_url"]
    assert second != first
    assert owner.get(first).status_code == 404
    assert menu(owner)["categories"][0]["items"][0]["photo_url"] == second

    assert owner.delete(url).status_code == 204
    assert db.scalar(select(func.count()).select_from(Photo)) == 0


def test_photo_can_be_removed(owner):
    url = f"{MENU}/items/{add_item(owner, add_category(owner))}/photo"
    owner.put(url, content=PNG)
    assert owner.delete(url).status_code == 204
    assert menu(owner)["categories"][0]["items"][0]["photo_url"] is None


@pytest.mark.parametrize(
    ("content", "status"),
    [(b"<svg onload=alert(1)>", 415), (b"", 415), (PNG + b"0" * 1_000_000, 413)],
)
def test_invalid_photo_is_refused(owner, content, status):
    url = f"{MENU}/items/{add_item(owner, add_category(owner))}/photo"
    assert owner.put(url, content=content).status_code == status
