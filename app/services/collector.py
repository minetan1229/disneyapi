"""Periodic collector for wait-time history, DPA sold-out transitions, status events, and webhook alerts."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Iterable

from app.constants import JST, PARKS
from app.database import Database, to_jst_date_str
from app.schemas import SyncResultResponse
from app.services.alerts import WebhookNotifier
from app.services.themeparks import ThemeParksClient
from app.services.weather import WeatherClient

logger = logging.getLogger(__name__)


class SnapshotCollector:
    """Collects live data from ThemeParks.wiki and Open-Meteo, persists it, and dispatches alerts."""

    def __init__(
        self,
        db: Database,
        themeparks: ThemeParksClient,
        weather: WeatherClient,
        notifier: WebhookNotifier | None = None,
        poll_interval_seconds: int = 300,
    ) -> None:
        self.db = db
        self.themeparks = themeparks
        self.weather = weather
        self.notifier = notifier
        self.poll_interval_seconds = max(30, poll_interval_seconds)
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()

    async def collect_once(
        self,
        parks: Iterable[str] | None = None,
        *,
        now_jst: datetime | None = None,
    ) -> SyncResultResponse:
        now = now_jst or datetime.now(JST)
        business_date = to_jst_date_str(now)
        recorded_at = now.isoformat(timespec="seconds")
        target_parks = list(parks) if parks is not None else list(PARKS.keys())

        weather_saved = False
        weather_code = None
        temperature_c = None
        precipitation_mm = None
        wind_speed_ms = None

        try:
            weather_resp = await self.weather.get_weather(days=2, bypass_cache=True)
            cur = weather_resp.current
            weather_code = cur.weather_code
            temperature_c = cur.temperature_c
            precipitation_mm = cur.precipitation_mm
            wind_speed_ms = cur.wind_speed_ms
            self.db.insert_weather_snapshot(
                {
                    "business_date": business_date,
                    "recorded_at": recorded_at,
                    "weather_code": weather_code,
                    "temperature_c": temperature_c,
                    "apparent_temperature_c": cur.apparent_temperature_c,
                    "humidity_pct": cur.humidity_pct,
                    "precipitation_mm": precipitation_mm,
                    "wind_speed_ms": wind_speed_ms,
                }
            )
            weather_saved = True
        except Exception as exc:  # pragma: no cover - defensive logging
            logger.warning("Failed to fetch weather during collection: %s", exc)

        wait_total = 0
        dpa_total = 0
        status_transitions_total = 0
        alerts_total = 0
        synced_parks: list[str] = []

        for park_code in target_parks:
            if park_code not in PARKS:
                continue
            items, _ = await self.themeparks.fetch_live_attractions(park_code, bypass_cache=True)

            wait_rows = [
                {
                    "park_code": park_code,
                    "business_date": business_date,
                    "recorded_at": recorded_at,
                    "hour_jst": now.hour,
                    "weekday_jst": now.weekday(),
                    "attraction_id": item.attraction_id,
                    "attraction_name": item.name_en,
                    "status": item.status,
                    "wait_minutes": item.wait_minutes,
                    "weather_code": weather_code,
                    "temperature_c": temperature_c,
                    "precipitation_mm": precipitation_mm,
                    "wind_speed_ms": wind_speed_ms,
                }
                for item in items
            ]
            wait_total += self.db.insert_wait_snapshots(wait_rows)

            status_events = self.db.record_status_transitions(
                park_code=park_code,
                business_date=business_date,
                recorded_at=recorded_at,
                observations=[
                    {
                        "attraction_id": item.attraction_id,
                        "attraction_name": item.name_en,
                        "status": item.status,
                    }
                    for item in items
                ],
            )
            status_transitions_total += len(status_events)

            dpa_obs = [
                {
                    "attraction_id": item.attraction_id,
                    "attraction_name": item.name_en,
                    "state": item.dpa.state,
                    "price_jpy": item.dpa.price_jpy,
                    "return_start": item.dpa.return_start,
                    "return_end": item.dpa.return_end,
                }
                for item in items
                if item.dpa is not None
            ]
            saved_dpa, dpa_reappeared = self.db.record_dpa_observations(
                park_code=park_code,
                business_date=business_date,
                recorded_at=recorded_at,
                observations=dpa_obs,
            )
            dpa_total += saved_dpa

            if self.notifier is not None:
                alerts_total += await self.notifier.evaluate_and_notify(
                    park_code=park_code,
                    recorded_at=recorded_at,
                    attractions=items,
                    status_events=status_events,
                    dpa_reappeared=dpa_reappeared,
                )

            synced_parks.append(park_code)

        return SyncResultResponse(
            synced_at_jst=recorded_at,
            business_date=business_date,
            parks_synced=synced_parks,
            wait_snapshots_saved=wait_total,
            dpa_observations_saved=dpa_total,
            status_transitions_detected=status_transitions_total,
            alerts_dispatched=alerts_total,
            weather_saved=weather_saved,
        )

    def start(self) -> None:
        if self._task is not None and not self._task.done():
            return
        self._stop_event.clear()
        self._task = asyncio.create_task(self._run_loop(), name="disneyapi-collector")

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                await self.collect_once()
            except Exception as exc:  # pragma: no cover - defensive background loop
                logger.warning("Background collection cycle failed: %s", exc)
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=self.poll_interval_seconds)
            except asyncio.TimeoutError:
                continue
