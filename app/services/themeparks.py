"""Async client for ThemeParks.wiki API (Tokyo Disneyland & Tokyo DisneySea)."""

from __future__ import annotations

import time
from datetime import datetime
from typing import Any

import httpx

from app.config import Settings
from app.constants import JST, PARKS, get_ja_name, is_outdoor, is_single_rider_known
from app.database import to_jst_date_str
from app.schemas import (
    AttractionWaitItem,
    DpaAttractionStatus,
    DpaDetail,
    ParkDpaResponse,
    ParkOperatingHours,
    ParkScheduleResponse,
    ParkSingleRiderResponse,
    ParkWaitTimesResponse,
    RefurbishmentItem,
    ShowtimeItem,
    SingleRiderItem,
)


def _parse_dpa(queue: dict[str, Any]) -> DpaDetail | None:
    paid = queue.get("PAID_RETURN_TIME")
    if not isinstance(paid, dict):
        return None
    state = str(paid.get("state") or "UNKNOWN").upper()
    price = paid.get("price") if isinstance(paid.get("price"), dict) else {}
    amount = price.get("amount")
    formatted = price.get("formatted")
    return DpaDetail(
        state=state,
        is_available=(state == "AVAILABLE"),
        price_jpy=int(amount) if isinstance(amount, (int, float)) else None,
        price_formatted=str(formatted) if formatted is not None else None,
        return_start=paid.get("returnStart"),
        return_end=paid.get("returnEnd"),
    )


def _parse_wait_item(raw: dict[str, Any]) -> AttractionWaitItem:
    queue = raw.get("queue") if isinstance(raw.get("queue"), dict) else {}
    standby = queue.get("STANDBY") if isinstance(queue.get("STANDBY"), dict) else {}
    single_rider = queue.get("SINGLE_RIDER") if isinstance(queue.get("SINGLE_RIDER"), dict) else {}

    wait_raw = standby.get("waitTime")
    sr_raw = single_rider.get("waitTime")
    name_en = str(raw.get("name") or "Unknown Attraction")

    return AttractionWaitItem(
        attraction_id=str(raw.get("id") or ""),
        name_en=name_en,
        name_ja=get_ja_name(name_en),
        status=str(raw.get("status") or "UNKNOWN").upper(),
        wait_minutes=int(wait_raw) if isinstance(wait_raw, (int, float)) else None,
        is_outdoor=is_outdoor(name_en),
        single_rider_wait=int(sr_raw) if isinstance(sr_raw, (int, float)) else None,
        dpa=_parse_dpa(queue),
        last_updated=raw.get("lastUpdated"),
    )


def _parse_show_item(raw: dict[str, Any]) -> ShowtimeItem:
    name_en = str(raw.get("name") or "Unknown Show")
    times: list[str] = []
    for st in raw.get("showtimes") or []:
        if isinstance(st, dict) and st.get("startTime"):
            times.append(str(st["startTime"]))
    return ShowtimeItem(
        show_id=str(raw.get("id") or ""),
        name_en=name_en,
        name_ja=get_ja_name(name_en),
        status=str(raw.get("status") or "UNKNOWN").upper(),
        showtimes_jst=times,
    )


def _extract_hhmm(iso_str: str | None) -> str | None:
    if not iso_str or len(iso_str) < 16:
        return None
    return iso_str[11:16]


class ThemeParksClient:
    """Fetches and caches live Tokyo Disney Resort data & schedules from ThemeParks.wiki."""

    def __init__(self, settings: Settings, http_client: httpx.AsyncClient | None = None) -> None:
        self.settings = settings
        self._http_client = http_client
        self._cache: dict[str, tuple[float, list[AttractionWaitItem], list[ShowtimeItem], str]] = {}
        self._schedule_cache: dict[str, tuple[float, list[ParkOperatingHours]]] = {}

    async def _get_json(self, url: str) -> dict[str, Any]:
        headers = {"User-Agent": self.settings.user_agent, "Accept": "application/json"}
        if self._http_client is not None:
            resp = await self._http_client.get(url, headers=headers, timeout=self.settings.http_timeout_seconds)
            resp.raise_for_status()
            return resp.json()
        async with httpx.AsyncClient(timeout=self.settings.http_timeout_seconds) as client:
            resp = await client.get(url, headers=headers)
            resp.raise_for_status()
            return resp.json()

    async def fetch_live_entities(
        self,
        park_code: str,
        *,
        bypass_cache: bool = False,
    ) -> tuple[list[AttractionWaitItem], list[ShowtimeItem], str]:
        park = PARKS[park_code]
        now_mono = time.monotonic()
        if not bypass_cache and park_code in self._cache:
            cached_at, items, shows, fetched_at_jst = self._cache[park_code]
            if now_mono - cached_at < self.settings.cache_ttl_seconds:
                return items, shows, fetched_at_jst

        url = f"{self.settings.themeparks_base_url.rstrip('/')}/entity/{park.entity_id}/live"
        payload = await self._get_json(url)
        raw_items = payload.get("liveData", [])
        attractions: list[AttractionWaitItem] = []
        shows: list[ShowtimeItem] = []
        for item in raw_items:
            etype = str(item.get("entityType", "ATTRACTION")).upper()
            if etype == "ATTRACTION":
                attractions.append(_parse_wait_item(item))
            elif etype == "SHOW":
                shows.append(_parse_show_item(item))

        fetched_at_jst = datetime.now(JST).isoformat(timespec="seconds")
        self._cache[park_code] = (now_mono, attractions, shows, fetched_at_jst)
        return attractions, shows, fetched_at_jst

    async def fetch_live_attractions(
        self,
        park_code: str,
        *,
        bypass_cache: bool = False,
    ) -> tuple[list[AttractionWaitItem], str]:
        attractions, _, fetched_at_jst = await self.fetch_live_entities(park_code, bypass_cache=bypass_cache)
        return attractions, fetched_at_jst

    async def fetch_park_schedule(
        self,
        park_code: str,
        *,
        days: int = 14,
        bypass_cache: bool = False,
    ) -> list[ParkOperatingHours]:
        park = PARKS[park_code]
        now_mono = time.monotonic()
        if not bypass_cache and park_code in self._schedule_cache:
            cached_at, cached_hours = self._schedule_cache[park_code]
            if now_mono - cached_at < max(300, self.settings.weather_cache_ttl_seconds):
                return cached_hours[:days]

        url = f"{self.settings.themeparks_base_url.rstrip('/')}/entity/{park.entity_id}/schedule"
        payload = await self._get_json(url)
        hours: list[ParkOperatingHours] = []
        for entry in payload.get("schedule", []):
            open_iso = entry.get("openingTime")
            close_iso = entry.get("closingTime")
            close_hhmm = _extract_hhmm(close_iso)
            early_close = bool(close_hhmm and close_hhmm < "20:00")
            hours.append(
                ParkOperatingHours(
                    date=str(entry.get("date") or ""),
                    schedule_type=str(entry.get("type") or "OPERATING"),
                    opening_time_jst=open_iso,
                    closing_time_jst=close_iso,
                    opening_hhmm=_extract_hhmm(open_iso),
                    closing_hhmm=close_hhmm,
                    early_close_notice=early_close,
                )
            )

        self._schedule_cache[park_code] = (now_mono, hours)
        return hours[:days]

    async def get_park_schedule_bundle(
        self,
        park_code: str,
        *,
        days: int = 14,
    ) -> ParkScheduleResponse:
        park = PARKS[park_code]
        attractions, shows, fetched_at_jst = await self.fetch_live_entities(park_code)
        upcoming = await self.fetch_park_schedule(park_code, days=days)
        today_str = to_jst_date_str(datetime.now(JST))
        today_hours = next((h for h in upcoming if h.date == today_str), upcoming[0] if upcoming else None)

        down = [
            RefurbishmentItem(
                attraction_id=a.attraction_id,
                name_en=a.name_en,
                name_ja=a.name_ja,
                status=a.status,
                last_updated=a.last_updated,
            )
            for a in attractions
            if a.status == "DOWN"
        ]
        refurbs = [
            RefurbishmentItem(
                attraction_id=a.attraction_id,
                name_en=a.name_en,
                name_ja=a.name_ja,
                status=a.status,
                last_updated=a.last_updated,
            )
            for a in attractions
            if a.status == "REFURBISHMENT"
        ]
        closed = [
            RefurbishmentItem(
                attraction_id=a.attraction_id,
                name_en=a.name_en,
                name_ja=a.name_ja,
                status=a.status,
                last_updated=a.last_updated,
            )
            for a in attractions
            if a.status == "CLOSED"
        ]

        return ParkScheduleResponse(
            park_code=park.code,
            park_name_ja=park.name_ja,
            fetched_at_jst=fetched_at_jst,
            today_hours=today_hours,
            upcoming_hours=upcoming,
            shows=shows,
            down_attractions=down,
            refurbishment_attractions=refurbs,
            closed_attractions=closed,
        )

    async def get_single_rider_comparison(self, park_code: str) -> ParkSingleRiderResponse:
        park = PARKS[park_code]
        items, fetched_at_jst = await self.fetch_live_attractions(park_code)
        sr_items: list[SingleRiderItem] = []

        for item in items:
            has_live_sr = item.single_rider_wait is not None
            if not has_live_sr and not is_single_rider_known(item.name_en):
                continue

            time_saved: int | None = None
            if item.wait_minutes is not None and item.single_rider_wait is not None:
                time_saved = max(0, item.wait_minutes - item.single_rider_wait)

            if has_live_sr and time_saved is not None:
                note = f"通常スタンバイより約{time_saved}分短縮見込み"
            elif has_live_sr:
                note = "シングルライダー実施中"
            elif item.status == "OPERATING":
                note = "シングルライダー対象施設（現在ライブ待ち時間未配信または休止中）"
            else:
                note = f"現在 {item.status}"

            sr_items.append(
                SingleRiderItem(
                    attraction_id=item.attraction_id,
                    name_en=item.name_en,
                    name_ja=item.name_ja,
                    status=item.status,
                    standby_wait_minutes=item.wait_minutes,
                    single_rider_wait_minutes=item.single_rider_wait,
                    single_rider_active=has_live_sr,
                    time_saved_minutes=time_saved,
                    note_ja=note,
                )
            )

        sr_items.sort(key=lambda x: (not x.single_rider_active, -(x.time_saved_minutes or 0), x.name_ja))
        return ParkSingleRiderResponse(
            park_code=park.code,
            park_name_ja=park.name_ja,
            fetched_at_jst=fetched_at_jst,
            eligible_count=len(sr_items),
            active_count=sum(1 for x in sr_items if x.single_rider_active),
            items=sr_items,
        )

    async def get_park_wait_times(
        self,
        park_code: str,
        *,
        operating_only: bool = False,
        sort_by: str = "wait_desc",
        bypass_cache: bool = False,
    ) -> ParkWaitTimesResponse:
        park = PARKS[park_code]
        items, fetched_at_jst = await self.fetch_live_attractions(park_code, bypass_cache=bypass_cache)
        filtered = [x for x in items if (not operating_only or x.status == "OPERATING")]

        if sort_by == "wait_desc":
            filtered.sort(key=lambda x: (x.wait_minutes is None, -(x.wait_minutes or 0), x.name_ja))
        elif sort_by == "wait_asc":
            filtered.sort(key=lambda x: (x.wait_minutes is None, x.wait_minutes or 0, x.name_ja))
        else:
            filtered.sort(key=lambda x: x.name_ja)

        operating_waits = [x.wait_minutes for x in items if x.status == "OPERATING" and x.wait_minutes is not None]
        avg_wait = round(sum(operating_waits) / len(operating_waits), 1) if operating_waits else None
        operating_count = sum(1 for x in items if x.status == "OPERATING")

        return ParkWaitTimesResponse(
            park_code=park.code,
            park_name_ja=park.name_ja,
            park_name_en=park.name_en,
            fetched_at_jst=fetched_at_jst,
            operating_count=operating_count,
            average_wait_minutes=avg_wait,
            attractions=filtered,
        )

    async def get_park_dpa(
        self,
        park_code: str,
        *,
        available_only: bool = False,
        bypass_cache: bool = False,
    ) -> ParkDpaResponse:
        park = PARKS[park_code]
        items, fetched_at_jst = await self.fetch_live_attractions(park_code, bypass_cache=bypass_cache)
        dpa_items: list[DpaAttractionStatus] = []
        for item in items:
            if item.dpa is None:
                continue
            if available_only and not item.dpa.is_available:
                continue
            dpa_items.append(
                DpaAttractionStatus(
                    park_code=park.code,
                    park_name_ja=park.name_ja,
                    attraction_id=item.attraction_id,
                    name_en=item.name_en,
                    name_ja=item.name_ja,
                    attraction_status=item.status,
                    wait_minutes=item.wait_minutes,
                    dpa=item.dpa,
                    last_updated=item.last_updated,
                )
            )

        dpa_items.sort(key=lambda x: (not x.dpa.is_available, -(x.dpa.price_jpy or 0), x.name_ja))
        available_count = sum(1 for x in dpa_items if x.dpa.is_available)
        sold_out_count = sum(1 for x in dpa_items if not x.dpa.is_available)

        return ParkDpaResponse(
            park_code=park.code,
            park_name_ja=park.name_ja,
            fetched_at_jst=fetched_at_jst,
            total_dpa_attractions=len(dpa_items),
            available_count=available_count,
            sold_out_count=sold_out_count,
            items=dpa_items,
        )
