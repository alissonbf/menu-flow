import time

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.report import summarize


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(tmp_path))


def now():
    return int(time.time() * 1000)


def position(id, at, **extra):
    data = {"id": id, "type": "position", "at": at, "fix_at": at, "lat": -10, "lng": -50, "accuracy": 8}
    return data | extra


def send(client, token, events, sent_at=None):
    body = {"sent_at": sent_at or now(), "events": events}
    return client.post(f"/api/courier/{token}/events", json=body)


def test_position_reaches_viewer(client):
    test = client.post("/api/tests").json()
    assert send(client, test["courier_token"], [position("evento-01", now())]).status_code == 204
    view = client.get(f"/api/viewer/{test['viewer_token']}").json()
    assert view["position"]["lat"] == -10
    assert view["position"]["age_seconds"] <= 1


def test_viewer_token_cannot_send_and_courier_token_cannot_view(client):
    test = client.post("/api/tests").json()
    assert send(client, test["viewer_token"], []).status_code == 404
    assert client.get(f"/api/viewer/{test['courier_token']}").status_code == 404


def test_resent_events_are_not_duplicated(client):
    test = client.post("/api/tests").json()
    event = position("evento-01", now())
    send(client, test["courier_token"], [event])
    send(client, test["courier_token"], [event])
    view = client.get(f"/api/viewer/{test['viewer_token']}").json()
    assert view["summary"]["positions"] == 1


def test_wrong_phone_clock_is_corrected(client):
    test = client.post("/api/tests").json()
    phone = now() - 3_600_000
    send(client, test["courier_token"], [position("evento-01", phone - 20_000)], sent_at=phone)
    view = client.get(f"/api/viewer/{test['viewer_token']}").json()
    assert 19 <= view["position"]["age_seconds"] <= 22


def test_incomplete_position_is_rejected(client):
    test = client.post("/api/tests").json()
    event = {"id": "evento-01", "type": "position", "at": now()}
    assert send(client, test["courier_token"], [event]).status_code == 422


def test_data_survives_restart(tmp_path):
    client = TestClient(create_app(tmp_path))
    test = client.post("/api/tests").json()
    send(client, test["courier_token"], [position("evento-01", now())])
    restarted = TestClient(create_app(tmp_path))
    view = restarted.get(f"/api/viewer/{test['viewer_token']}").json()
    assert view["summary"]["positions"] == 1


def test_csv_export(client):
    test = client.post("/api/tests").json()
    send(client, test["courier_token"], [position("evento-01", now())])
    lines = client.get(f"/api/viewer/{test['viewer_token']}/events.csv").text.splitlines()
    assert len(lines) == 2


def event(type, at, **extra):
    return {"type": type, "at": at, "received_at": at} | extra


def tick(at):
    return event("position", at, fix_at=at, lat=0, lng=0, accuracy=10)


def test_summary_finds_gap_caused_by_hidden_page():
    summary = summarize(
        [
            event("start", 0),
            tick(5_000),
            event("hidden", 6_000),
            event("visible", 64_000),
            tick(65_000),
            tick(70_000),
            event("stop", 71_000),
        ]
    )
    assert summary["gaps"] == [{"started_at": 5_000, "seconds": 60, "page_hidden": True}]
    assert summary["active_seconds"] == 71
    assert summary["ended"] is True


def test_summary_ignores_time_while_stopped():
    summary = summarize(
        [event("start", 0), tick(5_000), event("stop", 6_000), event("start", 600_000), tick(605_000)]
    )
    assert summary["gaps"] == []
    assert summary["ended"] is False
    assert summary["active_seconds"] == 11


def test_summary_counts_page_reload_as_gap():
    summary = summarize([event("start", 0), tick(5_000), event("resume", 40_000), tick(45_000)])
    assert summary["page_reloads"] == 1
    assert summary["gaps"][0]["seconds"] == 40
    assert summary["gaps"][0]["page_hidden"] is False


def test_summary_counts_silence_before_stop_as_gap():
    summary = summarize([event("start", 0), tick(5_000), event("stop", 45_000)])
    assert [gap["seconds"] for gap in summary["gaps"]] == [40]


def test_empty_response_does_not_claim_to_be_json(client):
    # O HTTP nativo do aplicativo falha ao interpretar um JSON vazio.
    test = client.post("/api/tests").json()
    response = send(client, test["courier_token"], [position("evento-01", now())])
    assert "content-type" not in response.headers
