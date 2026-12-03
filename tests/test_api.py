"""Unit and integration tests for disneyapi."""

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
                "STANDBY": {"waitTime": 115},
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
            "status": "CLOSED",
            "lastUpdated": "2026-12-04T02:00:00Z",
            "queue": {"STANDBY": {}},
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
        }
    ],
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


def _mock_transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "3cc919f1-d16d-43e0-8c3f-1dd269bd1a42/live" in url:
            return httpx.Response(200, json=SAMPLE_TDL_LIVE)
        if "67b290d5-3478-4f23-b601-2f8fb71ba803/live" in url:
            return httpx.Response(200, json=SAMPLE_TDS_LIVE)
        if "open-meteo.com" in url:
            return httpx.Response(200, json=SAMPLE_WEATHER)
        return httpx.Response(404, json={"error": "not found"})

    return httpx.MockTransport(handler)


@pytest.fixture()
def client(tmp_path: Path):
    cfg = Settings(
        db_path=tmp_path / "test.db",
        enable_scheduler=False,
        cache_ttl_seconds=0,
        weather_cache_ttl_seconds=0,
    )
    async_http = httpx.AsyncClient(transport=_mock_transport())
    tp = ThemeParksClient(cfg, http_client=async_http)
    wc = WeatherClient(cfg, http_client=async_http)
    app = create_app(cfg, themeparks_client=tp, weather_client=wc)
    with TestClient(app) as tc:
        yield tc


def test_health_and_dashboard(client: TestClient) -> None:
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    html = client.get("/")
    assert html.status_code == 200
    assert "DisneyAPI Dashboard" in html.text


def test_live_wait_times_and_filtering(client: TestClient) -> None:
    res = client.get("/api/v1/parks/tdl/wait-times?operating_only=true")
    assert res.status_code == 200
    body = res.json()
    assert body["park_code"] == "tdl"
    assert body["operating_count"] == 2
    assert len(body["attractions"]) == 2
    assert body["attractions"][0]["name_ja"] == "美女と野獣“魔法のものがたり”"
    assert body["attractions"][0]["wait_minutes"] == 115


def test_dpa_live_and_yesterday_sold_out_tracking(client: TestClient) -> None:
    # Live DPA
    res = client.get("/api/v1/parks/tdl/dpa")
    assert res.status_code == 200
    body = res.json()
    assert body["total_dpa_attractions"] == 2
    assert body["available_count"] == 1
    assert body["sold_out_count"] == 1

    # Simulate yesterday AVAILABLE -> FINISHED state transition in DB
    db: Database = client.app.state.db
    yesterday = to_jst_date_str(datetime.now(JST) - timedelta(days=1))
    db.record_dpa_observations(
        "tds",
        yesterday,
        f"{yesterday}T09:05:00+09:00",
        [
            {
                "attraction_id": "attr-frozen",
                "attraction_name": "Anna and Elsa's Frozen Journey",
                "state": "AVAILABLE",
                "price_jpy": 2500,
            }
        ],
    )
    db.record_dpa_observations(
        "tds",
        yesterday,
        f"{yesterday}T09:22:00+09:00",
        [
            {
                "attraction_id": "attr-frozen",
                "attraction_name": "Anna and Elsa's Frozen Journey",
                "state": "FINISHED",
                "price_jpy": 2500,
            }
        ],
    )

    yd = client.get("/api/v1/dpa/sold-out/yesterday?park=tds")
    assert yd.status_code == 200
    yd_body = yd.json()
    assert yd_body["date"] == yesterday
    assert yd_body["sold_out_count"] == 1
    rec = yd_body["records"][0]
    assert rec["name_ja"] == "アナとエルサのフローズンジャーニー"
    assert rec["sold_out"] is True
    assert rec["sold_out_time_hhmm"] == "09:22"
    assert rec["last_available_at_jst"] == f"{yesterday}T09:05:00+09:00"


def test_sync_history_and_png_graph(client: TestClient) -> None:
    sync = client.post("/api/v1/collector/sync?park=tdl")
    assert sync.status_code == 200
    assert sync.json()["wait_snapshots_saved"] == 3
    assert sync.json()["dpa_observations_saved"] == 2
    assert sync.json()["weather_saved"] is True

    hist = client.get("/api/v1/parks/tdl/wait-times/history")
    assert hist.status_code == 200
    assert hist.json()["total_snapshots"] == 3

    png = client.get("/api/v1/parks/tdl/wait-times/graph.png")
    assert png.status_code == 200
    assert png.headers["content-type"] == "image/png"
    assert png.content[:8] == b"\x89PNG\r\n\x1a\n"


def test_weather_and_predictions_and_curve_png(client: TestClient) -> None:
    w = client.get("/api/v1/weather?days=2")
    assert w.status_code == 200
    w_body = w.json()
    assert w_body["current"]["weather_ja"] == "晴れ"
    assert len(w_body["daily"]) == 2

    pred = client.get("/api/v1/parks/tdl/predictions?date=2026-12-04&hour=13&top_n=5")
    assert pred.status_code == 200
    p_body = pred.json()
    assert len(p_body["predictions"]) == 3
    assert p_body["predictions"][0]["predicted_wait_minutes"] > 0

    png = client.get("/api/v1/parks/tdl/predictions/graph.png?date=2026-12-04&top_n=3")
    assert png.status_code == 200
    assert png.headers["content-type"] == "image/png"
    assert png.content[:8] == b"\x89PNG\r\n\x1a\n"


def test_weather_factor_rain_vs_sunny() -> None:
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
    outdoor_factor, _ = compute_weather_factor(rainy, outdoor=True)
    indoor_factor, _ = compute_weather_factor(rainy, outdoor=False)
    assert outdoor_factor < 0.7
    assert indoor_factor > 1.05
