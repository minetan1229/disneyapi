"""Unit and integration tests for disneyapi (all endpoints & services)."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.constants import JST
from app.database import Database, to_jst_date_str
from app.main import create_app
from app.schemas import WeatherHourlyPoint
from app.services.alerts import WebhookNotifier
from app.services.predictor import compute_weather_factor
from app.services.themeparks import ThemeParksClient
from app.services.weather import WeatherClient

SAMPLE_TDL_LIVE: dict[str, Any] = {
    "id": "3cc919f1-d16d-43e0-8c3f-1dd269bd1a42",
    "name": "Tokyo Disneyland",
    "liveData": [
        {
            "id": "attr-beauty",
            "name": "Enchanted Tale of Beauty and the Beast",
            "entityType": "ATTRACTION",
            "status": "OPERATING",
            "lastUpdated": "2026-12-04T02:00:00Z",
            "queue": {
                "STANDBY": {"waitTime": 60},
                "PAID_RETURN_TIME": {
                    "state": "AVAILABLE",
                    "price": {"amount": 2500, "currency": "JPY", "formatted": "¥2,500"},
                    "returnStart": "2026-12-04T14:00:00+09:00",
                    "returnEnd": "2026-12-04T15:00:00+09:00",
                },
            },
        },
        {
            "id": "attr-splash",
            "name": "Splash Mountain",
            "entityType": "ATTRACTION",
            "status": "OPERATING",
            "lastUpdated": "2026-12-04T02:00:00Z",
            "queue": {
                "STANDBY": {"waitTime": 65},
                "PAID_RETURN_TIME": {
                    "state": "FINISHED",
                    "price": {"amount": 1500, "currency": "JPY", "formatted": "¥1,500"},
                    "returnStart": None,
                    "returnEnd": None,
                },
            },
        },
        {
            "id": "attr-smallworld",
            "name": "“it's a small world”",
            "entityType": "ATTRACTION",
            "status": "REFURBISHMENT",
            "lastUpdated": "2026-12-04T02:00:00Z",
            "queue": {"STANDBY": {}},
        },
        {
            "id": "show-parade",
            "name": "Disney Harmony in Color",
            "entityType": "SHOW",
            "status": "OPERATING",
            "showtimes": [{"startTime": "2026-12-04T13:00:00+09:00"}],
        },
    ],
}

SAMPLE_TDS_LIVE: dict[str, Any] = {
    "id": "67b290d5-3478-4f23-b601-2f8fb71ba803",
    "name": "Tokyo DisneySea",
    "liveData": [
        {
            "id": "attr-frozen",
            "name": "Anna and Elsa's Frozen Journey",
            "entityType": "ATTRACTION",
            "status": "OPERATING",
            "lastUpdated": "2026-12-04T02:00:00Z",
            "queue": {
                "STANDBY": {"waitTime": 160},
                "PAID_RETURN_TIME": {
                    "state": "FINISHED",
                    "price": {"amount": 2500, "currency": "JPY", "formatted": "¥2,500"},
                    "returnStart": None,
                    "returnEnd": None,
                },
            },
        },
        {
            "id": "attr-indy",
            "name": "Indiana Jones Adventure®: Temple of the Crystal Skull",
            "entityType": "ATTRACTION",
            "status": "OPERATING",
            "lastUpdated": "2026-12-04T02:00:00Z",
            "queue": {
                "STANDBY": {"waitTime": 90},
                "SINGLE_RIDER": {"waitTime": 25},
            },
        },
    ],
}

SAMPLE_SCHEDULE: dict[str, Any] = {
    "schedule": [
        {
            "date": "2026-12-04",
            "type": "OPERATING",
            "openingTime": "2026-12-04T09:00:00+09:00",
            "closingTime": "2026-12-04T18:30:00+09:00",
        },
        {
            "date": "2026-12-05",
            "type": "OPERATING",
            "openingTime": "2026-12-05T09:00:00+09:00",
            "closingTime": "2026-12-05T21:00:00+09:00",
        },
    ]
}

SAMPLE_WEATHER: dict[str, Any] = {
    "current": {
        "time": "2026-12-04T11:00",
        "temperature_2m": 15.2,
        "apparent_temperature": 13.8,
        "relative_humidity_2m": 52,
        "precipitation": 0.0,
        "weather_code": 1,
        "wind_speed_10m": 4.2,
    },
    "hourly": {
        "time": [f"2026-12-04T{h:02d}:00" for h in range(24)],
        "temperature_2m": [12.0 + (h % 6) for h in range(24)],
        "precipitation_probability": [10 for _ in range(24)],
        "precipitation": [0.0 for _ in range(24)],
        "weather_code": [1 for _ in range(24)],
        "wind_speed_10m": [4.0 for _ in range(24)],
    },
    "daily": {
        "time": ["2026-12-04", "2026-12-05"],
        "weather_code": [1, 63],
        "temperature_2m_max": [17.0, 13.0],
        "temperature_2m_min": [9.0, 7.0],
        "precipitation_probability_max": [10, 80],
        "precipitation_sum": [0.0, 12.5],
        "wind_speed_10m_max": [5.5, 11.2],
    },
}


@pytest.fixture()
def webhook_sink() -> list[dict[str, Any]]:
    return []


@pytest.fixture()
def live_state() -> dict[str, Any]:
    import copy

    return {"tdl": copy.deepcopy(SAMPLE_TDL_LIVE), "tds": copy.deepcopy(SAMPLE_TDS_LIVE)}


@pytest.fixture()
def client(tmp_path: Path, webhook_sink: list[dict[str, Any]], live_state: dict[str, Any]):
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if request.method == "POST" and "webhook.test" in url:
            webhook_sink.append({"url": url, "body": request.read().decode("utf-8")})
            return httpx.Response(204)
        if "3cc919f1-d16d-43e0-8c3f-1dd269bd1a42/live" in url:
            return httpx.Response(200, json=live_state["tdl"])
        if "67b290d5-3478-4f23-b601-2f8fb71ba803/live" in url:
            return httpx.Response(200, json=live_state["tds"])
        if "/schedule" in url:
            return httpx.Response(200, json=SAMPLE_SCHEDULE)
        if "open-meteo.com" in url:
            return httpx.Response(200, json=SAMPLE_WEATHER)
        return httpx.Response(404, json={"error": "not found"})

    cfg = Settings(
        db_path=tmp_path / "test.db",
        enable_scheduler=False,
        cache_ttl_seconds=0,
        weather_cache_ttl_seconds=0,
    )
    async_http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    db = Database(cfg.db_path)
    tp = ThemeParksClient(cfg, http_client=async_http)
    wc = WeatherClient(cfg, http_client=async_http)
    notifier = WebhookNotifier(db=db, settings=cfg, http_client=async_http)
    app = create_app(cfg, themeparks_client=tp, weather_client=wc, webhook_notifier=notifier)
    with TestClient(app) as tc:
        yield tc


def test_health_and_dashboard(client: TestClient) -> None:
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    html = client.get("/")
    assert html.status_code == 200
    assert "DisneyAPI Dashboard" in html.text


def test_live_wait_times_and_dpa_yesterday(client: TestClient) -> None:
    res = client.get("/api/v1/parks/tdl/wait-times?operating_only=true")
    assert res.status_code == 200
    assert res.json()["operating_count"] == 2

    db: Database = client.app.state.db
    yesterday = to_jst_date_str(datetime.now(JST) - timedelta(days=1))
    db.record_dpa_observations(
        "tds",
        yesterday,
        f"{yesterday}T09:05:00+09:00",
        [{"attraction_id": "attr-frozen", "attraction_name": "Anna and Elsa's Frozen Journey", "state": "AVAILABLE", "price_jpy": 2500}],
    )
    db.record_dpa_observations(
        "tds",
        yesterday,
        f"{yesterday}T09:22:00+09:00",
        [{"attraction_id": "attr-frozen", "attraction_name": "Anna and Elsa's Frozen Journey", "state": "FINISHED", "price_jpy": 2500}],
    )
    yd = client.get("/api/v1/dpa/sold-out/yesterday?park=tds")
    assert yd.status_code == 200
    assert yd.json()["records"][0]["sold_out_time_hhmm"] == "09:22"


def test_schedule_shows_and_refurbishments(client: TestClient) -> None:
    res = client.get("/api/v1/parks/tdl/schedule?days=5")
    assert res.status_code == 200
    body = res.json()
    assert body["upcoming_hours"][0]["early_close_notice"] is True
    assert len(body["shows"]) == 1
    assert len(body["refurbishment_attractions"]) == 1
    assert body["refurbishment_attractions"][0]["name_ja"] == "イッツ・ア・スモールワールド"


def test_crowd_score_and_bargain_ranking(client: TestClient) -> None:
    res = client.get("/api/v1/parks/tdl/crowd")
    assert res.status_code == 200
    body = res.json()
    assert 0 <= body["crowd_score"] <= 100
    assert body["operating_count"] == 2
    # Beauty & the Beast is 60 min vs higher baseline -> appears in bargain list
    names = [b["name_ja"] for b in body["bargain_attractions"]]
    assert "美女と野獣“魔法のものがたり”" in names


def test_single_rider_comparison(client: TestClient) -> None:
    res = client.get("/api/v1/parks/tds/single-rider")
    assert res.status_code == 200
    body = res.json()
    assert body["active_count"] == 1
    indy = body["items"][0]
    assert indy["standby_wait_minutes"] == 90
    assert indy["single_rider_wait_minutes"] == 25
    assert indy["time_saved_minutes"] == 65


def test_downtime_detection_and_webhook_alerts(
    client: TestClient,
    webhook_sink: list[dict[str, Any]],
    live_state: dict[str, Any],
) -> None:
    # Register a Discord down_alert rule for TDS
    r_rule = client.post(
        "/api/v1/alerts/rules",
        json={
            "name": "TDSシス調通知",
            "park_code": "tds",
            "rule_type": "down_alert",
            "webhook_url": "https://webhook.test/discord",
            "webhook_type": "discord",
            "cooldown_minutes": 10,
        },
    )
    assert r_rule.status_code == 201
    rule_id = r_rule.json()["id"]

    # First sync establishes baseline OPERATING
    s1 = client.post("/api/v1/collector/sync?park=tds")
    assert s1.status_code == 200
    assert s1.json()["status_transitions_detected"] == 0

    # Flip Frozen to DOWN and sync again -> triggers status event + webhook
    live_state["tds"]["liveData"][0]["status"] = "DOWN"
    s2 = client.post("/api/v1/collector/sync?park=tds")
    assert s2.status_code == 200
    assert s2.json()["status_transitions_detected"] == 1
    assert s2.json()["alerts_dispatched"] == 1
    assert len(webhook_sink) == 1
    import json
    assert "シス調検知" in json.loads(webhook_sink[0]["body"])["content"]

    # Check status changes endpoint
    sc = client.get("/api/v1/parks/tds/status/changes")
    assert sc.status_code == 200
    assert len(sc.json()["currently_down"]) == 1
    assert sc.json()["transitions"][0]["new_status"] == "DOWN"

    # Check alert delivery history & test webhook & delete rule
    hist = client.get("/api/v1/alerts/history")
    assert hist.status_code == 200
    assert len(hist.json()) == 1
    assert hist.json()[0]["success"] is True

    test_res = client.post(
        "/api/v1/alerts/test",
        json={"webhook_url": "https://webhook.test/discord", "webhook_type": "discord"},
    )
    assert test_res.status_code == 200
    assert test_res.json()["success"] is True

    del_res = client.delete(f"/api/v1/alerts/rules/{rule_id}")
    assert del_res.status_code == 200


def test_heatmap_json_and_png(client: TestClient) -> None:
    hm = client.get("/api/v1/parks/tds/heatmap")
    assert hm.status_code == 200
    body = hm.json()
    assert len(body["cells"]) == 7 * 13
    assert len(body["best_windows"]) == 5

    png = client.get("/api/v1/parks/tds/heatmap.png")
    assert png.status_code == 200
    assert png.headers["content-type"] == "image/png"
    assert png.content[:8] == b"\x89PNG\r\n\x1a\n"


def test_weather_and_predictions_and_graphs(client: TestClient) -> None:
    assert client.get("/api/v1/weather?days=2").status_code == 200
    assert client.get("/api/v1/parks/tdl/predictions?date=2026-12-04&hour=13").status_code == 200
    assert client.get("/api/v1/parks/tdl/wait-times/graph.png").content[:8] == b"\x89PNG\r\n\x1a\n"
    assert client.get("/api/v1/parks/tdl/predictions/graph.png?date=2026-12-04").content[:8] == b"\x89PNG\r\n\x1a\n"

    rainy = WeatherHourlyPoint(
        time_jst="2026-12-05T13:00",
        hour_jst=13,
        temperature_c=12.0,
        precipitation_probability_pct=90,
        precipitation_mm=5.5,
        wind_speed_ms=11.0,
        weather_code=65,
        weather_ja="強い雨",
        severity="heavy_rain",
    )
    assert compute_weather_factor(rainy, outdoor=True)[0] < 0.7
    assert compute_weather_factor(rainy, outdoor=False)[0] > 1.05
