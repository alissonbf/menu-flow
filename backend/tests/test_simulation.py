import pytest
from app.simulation import Simulation, advance
from app.streets import Streets, meters, simplify
from test_delivery import assign, courier, locate, ready, start, trip  # noqa: F401
from test_orders import customer, shop  # noqa: F401

# Um quarteirão: a rua sobe, vira à direita e chega à Rua das Flores.
CORNERS = [(-23.550, -46.630), (-23.551, -46.630), (-23.551, -46.629), (-23.560, -46.600)]


@pytest.fixture
def streets():
    return Streets(
        {
            "points": CORNERS,
            "links": [[0, 1, 0], [1, 2, 1], [2, 3, 2]],
            "names": ["Rua Treze de Maio", "Rua das Flores", "Avenida São João"],
            "places": {"Centro": [-23.5511, -46.6289]},
        }
    )


def test_names_are_compared_without_accents_or_short_forms():
    assert simplify("Av. São João") == simplify("avenida sao joao")


def test_find(streets):
    assert streets.find("R. das Flores", "Centro") == CORNERS[2]
    assert streets.find("Rua que não existe", "centro") == (-23.5511, -46.6289)
    assert streets.find("Rua que não existe", "Outro") is None


def test_route_follows_the_streets(streets):
    assert streets.route(CORNERS[0], CORNERS[2]) == CORNERS[:3]


def test_advance_stops_at_the_end():
    path = CORNERS[:3]
    half = meters(*path[:2]) / 2
    assert advance(path, half)[0] == pytest.approx((-23.5505, -46.630))
    assert advance(path, 10_000) == [CORNERS[2]]


def test_courier_moves_to_the_stop(app, sessions, streets, trip, customer, courier):  # noqa: F811
    app.state.simulated_location = streets
    (first, a), (second, b) = trip
    simulation = Simulation(streets)

    def step(seconds):
        simulation.last_step -= seconds
        with sessions() as db:
            simulation.step(db)
        return customer.get(second).json()["delivery"]["position"]

    assert (step(0)["lat"], step(0)["lng"]) == pytest.approx(CORNERS[1], abs=1e-4)
    assert step(60)["lat"] == pytest.approx(CORNERS[2][0], abs=1e-4)

    # A posição do celular não atrapalha a simulada.
    assert locate(courier, lat=10).json() == {"active": True}
    assert customer.get(first).json()["delivery"]["position"]["lat"] != 10

    state = courier.get("/api/delivery").json()
    assert state["simulated_location"] and state["stops"][0]["map_point"]
    for id in (a, b):
        courier.post(f"/api/delivery/orders/{id}/deliver")
    with sessions() as db:
        simulation.step(db)
    assert simulation.trips == {}


def test_without_simulation_the_map_point_is_empty(trip, courier):  # noqa: F811
    state = courier.get("/api/delivery").json()
    assert not state["simulated_location"] and state["stops"][0]["map_point"] is None
