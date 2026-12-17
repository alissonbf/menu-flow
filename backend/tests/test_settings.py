from datetime import datetime
from types import SimpleNamespace

import pytest

from app.hours import has_overlap, is_open, next_opening

RESTAURANT = {
    "name": "Cantina",
    "phone": "(11) 3333-4444",
    "timezone": "America/Sao_Paulo",
    "delivery_fee_cents": 700,
    "minimum_order_cents": 2500,
}
ALWAYS = [{"weekday": day, "opens": 0, "closes": 0} for day in range(7)]


def period(weekday, opens, closes):
    return SimpleNamespace(weekday=weekday, opens=opens * 60, closes=closes * 60)


def at(day, hour, minute=0):
    return datetime(2026, 12, 13 + day, hour, minute)  # 14/12/2026 é segunda-feira


@pytest.mark.parametrize(
    ("moment", "expected"),
    [
        (at(1, 17, 59), False),
        (at(1, 18), True),
        (at(1, 23, 59), True),
        (at(2, 1, 59), True),  # madrugada de terça ainda é o turno de segunda
        (at(2, 2), False),
        (at(2, 18), False),
    ],
)
def test_period_can_cross_midnight(moment, expected):
    assert is_open([period(0, 18, 2)], moment) is expected


def test_sunday_night_continues_on_monday():
    assert is_open([period(6, 20, 1)], at(1, 0, 30))
    assert not is_open([period(6, 20, 1)], at(1, 1))


def test_overlap():
    assert not has_overlap([])
    assert not has_overlap([period(0, 11, 14), period(0, 18, 23)])
    assert not has_overlap([period(0, 18, 0), period(1, 0, 3)])
    assert has_overlap([period(0, 11, 15), period(0, 14, 18)])
    assert has_overlap([period(0, 18, 2), period(1, 1, 5)])
    assert has_overlap([period(6, 20, 2), period(0, 1, 5)])
    assert not has_overlap([period(day, 0, 0) for day in range(7)])


def test_status_follows_the_setup(owner, attendant):
    def status():
        return owner.get("/api/panel/settings").json()["status"]

    missing = owner.get("/api/panel/settings").json()["missing"]
    assert missing == ["restaurant", "delivery_fee", "hours", "neighborhoods", "menu"]

    assert owner.put("/api/panel/settings", json=RESTAURANT).status_code == 200
    assert owner.put("/api/panel/settings/hours", json=ALWAYS).status_code == 200
    assert owner.post("/api/panel/settings/neighborhoods", json={"name": "Centro"}).is_success
    category = owner.post("/api/panel/menu/categories", json={"name": "Pratos"}).json()["id"]
    item = {
        "category_id": category,
        "name": "Lasanha",
        "price_cents": 3500,
        "visible": True,
        "group_ids": [],
    }
    assert status() == "incomplete"
    assert owner.post("/api/panel/menu/items", json=item).status_code == 201
    assert status() == "open"

    assert attendant.put("/api/panel/settings/paused", json={"paused": True}).is_success
    assert status() == "paused"
    attendant.put("/api/panel/settings/paused", json={"paused": False})
    owner.put("/api/panel/settings/hours", json=[])
    assert status() == "incomplete"


def test_free_delivery_is_different_from_fee_not_set(owner):
    body = RESTAURANT | {"delivery_fee_cents": 0}
    assert "delivery_fee" not in owner.put("/api/panel/settings", json=body).json()["missing"]


@pytest.mark.parametrize(
    "wrong",
    [
        {"delivery_fee_cents": -1},
        {"minimum_order_cents": 12.5},
        {"name": "  "},
        {"name": "a\x00b"},
        {"phone": "123"},
        {"timezone": "Marte"},
    ],
)
def test_invalid_settings_are_refused(owner, wrong):
    assert owner.put("/api/panel/settings", json=RESTAURANT | wrong).status_code == 422


def test_overlapping_hours_keep_the_previous_ones(owner):
    owner.put("/api/panel/settings/hours", json=ALWAYS)
    wrong = [{"weekday": 0, "opens": 600, "closes": 900}, {"weekday": 0, "opens": 800, "closes": 950}]
    assert owner.put("/api/panel/settings/hours", json=wrong).status_code == 422
    assert owner.get("/api/panel/settings").json()["hours"] == ALWAYS


def test_same_neighborhood_is_not_added_twice(owner):
    url = "/api/panel/settings/neighborhoods"
    added = owner.post(url, json={"name": "São José"})
    assert added.status_code == 201
    assert owner.post(url, json={"name": " sao  jose "}).status_code == 409
    id = added.json()["neighborhoods"][0]["id"]
    assert owner.delete(f"{url}/{id}").status_code == 204
    assert owner.delete(f"{url}/{id}").status_code == 404


def test_next_opening():
    week = [period(0, 11, 14), period(0, 18, 23)]
    assert next_opening(week, at(1, 9)) == (0, 11 * 60)
    assert next_opening(week, at(1, 15)) == (0, 18 * 60)
    assert next_opening(week, at(1, 23, 30)) == (0, 11 * 60)  # só na semana seguinte
    assert next_opening(week, at(7, 12)) == (0, 11 * 60)
    assert next_opening([], at(1, 9)) is None


def test_without_payment_the_restaurant_does_not_open(app, owner):
    app.state.simulated_payment = False
    assert "payment" in owner.get("/api/panel/settings").json()["missing"]
