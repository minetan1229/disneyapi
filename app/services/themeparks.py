"""Async client for ThemeParks.wiki API (Tokyo Disneyland & Tokyo DisneySea)."""

from __future__ import annotations

import time
from datetime import datetime
from typing import Any

import httpx

from app.config import Settings
from app.constants import JST, PARKS, get_ja_name, is_outdoor
from app.schemas import (
    AttractionWaitItem,
    DpaAttractionStatus,
    DpaDetail,
    ParkDpaResponse,
    ParkWaitTimesResponse,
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


class ThemeParksClient:
    """Fetches and caches live Tokyo Disney Resort data from ThemeParks.wiki."""

    def __init__(self, settings: Settings, http_client: httpx.AsyncClient | None = None) -> None:
        self.settings = settings
        self._http_client = http_client
        self._cache: dict[str, tuple[float, list[AttractionWaitItem], str]] = {}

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

    async def fetch_live_attractions(
        self,
        park_code: str,
        *,
        bypass_cache: bool = False,
    ) -> tuple[list[AttractionWaitItem], str]:
        park = PARKS[park_code]
        now_mono = time.monotonic()
        if not bypass_cache and park_code in self._cache:
            cached_at, items, fetched_at_jst = self._cache[park_code]
            if now_mono - cached_at < self.settings.cache_ttl_seconds:
                return items, fetched_at_jst

        url = f"{self.settings.themeparks_base_url.rstrip('/')}/entity/{park.entity_id}/live"
        payload = await self._get_json(url)
        raw_items = payload.get("liveData", [])
        attractions = [
            _parse_wait_item(item)
            for item in raw_items
            if str(item.get("entityType", "ATTRACTION")).upper() == "ATTRACTION"
        ]
        fetched_at_jst = datetime.now(JST).isoformat(timespec="seconds")
        self._cache[park_code] = (now_mono, attractions, fetched_at_jst)
        return attractions, fetched_at_jst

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
