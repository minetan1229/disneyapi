"""DPA live status, yesterday's sold-out time, and manual sync endpoints."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request

from app.constants import JST, PARKS, get_ja_name
from app.database import SOLD_OUT_STATES, to_jst_date_str
from app.schemas import (
    DpaSoldOutRecord,
    DpaSoldOutResponse,
    ParkDpaResponse,
    SyncResultResponse,
)

router = APIRouter(prefix="/api/v1", tags=["DPA & Sync"])

ParkCode = Literal["tdl", "tds"]


def _format_sold_out_records(rows: list[dict]) -> list[DpaSoldOutRecord]:
    records: list[DpaSoldOutRecord] = []
    for r in rows:
        sold_out_at = r.get("sold_out_at")
        hhmm = str(sold_out_at)[11:16] if sold_out_at and len(str(sold_out_at)) >= 16 else None
        p_code = r["park_code"]
        name_en = r["attraction_name"]
        records.append(
            DpaSoldOutRecord(
                park_code=p_code,
                park_name_ja=PARKS[p_code].name_ja if p_code in PARKS else p_code,
                attraction_id=r["attraction_id"],
                name_en=name_en,
                name_ja=get_ja_name(name_en),
                price_jpy=r.get("price_jpy"),
                latest_state=r["latest_state"],
                sold_out=(sold_out_at is not None or str(r["latest_state"]).upper() in SOLD_OUT_STATES),
                sold_out_at_jst=sold_out_at,
                sold_out_time_hhmm=hhmm,
                last_available_at_jst=r.get("last_available_at"),
                reappeared_at_jst=r.get("reappeared_at"),
                first_seen_at_jst=r["first_seen_at"],
                updated_at_jst=r["updated_at"],
            )
        )
    return records


@router.get("/parks/{park}/dpa", response_model=ParkDpaResponse, summary="現在のDPA販売状況を取得")
async def get_live_dpa(
    park: ParkCode,
    request: Request,
    available_only: bool = Query(False, description="現在販売中(AVAILABLE)のDPAのみ返す"),
) -> ParkDpaResponse:
    try:
        return await request.app.state.themeparks.get_park_dpa(park, available_only=available_only)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"ThemeParks.wiki API error: {exc}") from exc


@router.get(
    "/dpa/sold-out/yesterday",
    response_model=DpaSoldOutResponse,
    summary="昨日のDPA売り切れ時間（なくなった時間）を取得",
)
async def get_yesterday_dpa_sold_out(
    request: Request,
    park: ParkCode | None = Query(None, description="tdl または tds で絞り込み（省略時は両パーク）"),
) -> DpaSoldOutResponse:
    yesterday = to_jst_date_str(datetime.now(JST) - timedelta(days=1))
    rows = request.app.state.db.get_dpa_sold_out_by_date(yesterday, park_code=park)
    records = _format_sold_out_records(rows)
    sold_out_count = sum(1 for r in records if r.sold_out)
    note = (
        None
        if records
        else "昨日のDPA収集ログがまだありません。サーバーを常時起動して定期収集するか、デモ確認には scripts/seed_demo.py を実行してください。"
    )
    return DpaSoldOutResponse(
        date=yesterday,
        park_filter=park,
        total_tracked=len(records),
        sold_out_count=sold_out_count,
        records=records,
        note=note,
    )


@router.get(
    "/dpa/sold-out",
    response_model=DpaSoldOutResponse,
    summary="指定日のDPA売り切れ時間（なくなった時間）を取得",
)
async def get_dpa_sold_out_by_date(
    request: Request,
    date: str | None = Query(None, description="対象日 (YYYY-MM-DD, JST)。省略時は本日"),
    park: ParkCode | None = Query(None, description="tdl または tds で絞り込み（省略時は両パーク）"),
) -> DpaSoldOutResponse:
    target_date = date or to_jst_date_str(datetime.now(JST))
    rows = request.app.state.db.get_dpa_sold_out_by_date(target_date, park_code=park)
    records = _format_sold_out_records(rows)
    sold_out_count = sum(1 for r in records if r.sold_out)
    note = None if records else f"{target_date} のDPA収集ログがまだありません。"
    return DpaSoldOutResponse(
        date=target_date,
        park_filter=park,
        total_tracked=len(records),
        sold_out_count=sold_out_count,
        records=records,
        note=note,
    )


@router.post("/collector/sync", response_model=SyncResultResponse, summary="最新データ（待ち時間・DPA・天気）を今すぐ収集してDB保存")
async def trigger_manual_sync(
    request: Request,
    park: ParkCode | None = Query(None, description="tdl または tds のみ同期（省略時は両パーク）"),
) -> SyncResultResponse:
    parks = [park] if park else None
    try:
        return await request.app.state.collector.collect_once(parks=parks)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Sync failed: {exc}") from exc
