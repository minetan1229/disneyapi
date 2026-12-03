"""FastAPI application entrypoint for disneyapi."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app import __version__
from app.config import Settings, get_settings
from app.database import Database
from app.routers import alerts, dpa, insights, predictions, wait_times, weather
from app.services.alerts import WebhookNotifier
from app.services.collector import SnapshotCollector
from app.services.crowd import CrowdAnalyzer
from app.services.predictor import WaitTimePredictor
from app.services.themeparks import ThemeParksClient
from app.services.weather import WeatherClient

STATIC_DIR = Path(__file__).resolve().parent / "static"


def create_app(
    settings: Settings | None = None,
    *,
    themeparks_client: ThemeParksClient | None = None,
    weather_client: WeatherClient | None = None,
    webhook_notifier: WebhookNotifier | None = None,
) -> FastAPI:
    cfg = settings or get_settings()
    db = Database(cfg.db_path)
    tp = themeparks_client or ThemeParksClient(cfg)
    wc = weather_client or WeatherClient(cfg)
    notifier = webhook_notifier or WebhookNotifier(db=db, settings=cfg)
    collector = SnapshotCollector(
        db=db,
        themeparks=tp,
        weather=wc,
        notifier=notifier,
        poll_interval_seconds=cfg.poll_interval_seconds,
    )
    predictor = WaitTimePredictor(db=db, themeparks=tp, weather=wc)
    crowd = CrowdAnalyzer(db=db, themeparks=tp)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        if cfg.enable_scheduler:
            collector.start()
        try:
            yield
        finally:
            await collector.stop()

    app = FastAPI(
        title=cfg.app_name,
        version=__version__,
        description=(
            "東京ディズニーランド(TDL)・東京ディズニーシー(TDS)のリアルタイム待ち時間、"
            "待ち時間推移グラフ(PNG/JSON)、DPA販売状況、昨日のDPA売り切れ時間、"
            "舞浜の天気予報、天気×履歴ベースの待ち時間予測、混雑度スコア＆狙い目ランキング、"
            "開園時間・休止情報、シングルライダー比較、シス調検知＆Webhook通知、"
            "曜日×時間帯ヒートマップを提供するREST API。"
        ),
        lifespan=lifespan,
    )

    app.state.settings = cfg
    app.state.db = db
    app.state.themeparks = tp
    app.state.weather = wc
    app.state.notifier = notifier
    app.state.collector = collector
    app.state.predictor = predictor
    app.state.crowd = crowd

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(wait_times.router)
    app.include_router(dpa.router)
    app.include_router(weather.router)
    app.include_router(predictions.router)
    app.include_router(insights.router)
    app.include_router(alerts.router)

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/health", tags=["System"], summary="ヘルスチェックとDB蓄積件数")
    async def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "version": __version__,
            "scheduler_enabled": cfg.enable_scheduler,
            "poll_interval_seconds": cfg.poll_interval_seconds,
            "database": app.state.db.get_summary_counts(),
        }

    return app


app = create_app()
