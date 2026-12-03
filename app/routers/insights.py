"""Schedule, refurbishments, crowd score, bargain ranking, single rider, status changes, and heatmap endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request, Response

from app.constants import JST, PARKS, get_ja_name
from app.database import to_jst_date_str
from app.schemas import (
    ParkCrowdResponse,
    ParkHeatmapResponse,
    ParkScheduleResponse,
    ParkSingleRiderResponse,
    ParkStatusChangesResponse,
    RefurbishmentItem,
    StatusTransitionItem,
)
from app.services.charts import render_heatmap_png

router = APIRouter(prefix="/api/v1/parks", tags=["Park Insights & Schedule"])

ParkCode = Literal["tdl", "tds"]


@router.get("/{park}/schedule", response_model=ParkScheduleResponse, summary="開園時間・ショー時刻・休止(リハブ)情報を取得")
async def get_park_schedule(
    park: ParkCode,
    request: Request,
    days: int = Query(14, ge=1, le=30, description="営業カレンダー取得日数"),
) -> ParkScheduleResponse:
    try:
        return await request.app.state.themeparks.get_park_schedule_bundle(park, days=days)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"ThemeParks.wiki schedule error: {exc}") from exc


@router.get("/{park}/crowd", response_model=ParkCrowdResponse, summary="パーク混雑度スコア(0-100)と今が狙い目ランキングを取得")
async def get_park_crowd(
    park: ParkCode,
    request: Request,
    top_n: int = Query(8, ge=1, le=30, description="狙い目アトラクション表示件数"),
) -> ParkCrowdResponse:
    try:
        return await request.app.state.crowd.get_crowd_status(park, top_n=top_n)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Crowd analysis error: {exc}") from exc


@router.get("/{park}/single-rider", response_model=ParkSingleRiderResponse, summary="シングルライダー待ち時間比較を取得")
async def get_single_rider(
    park: ParkCode,
    request: Request,
) -> ParkSingleRiderResponse:
    try:
        return await request.app.state.themeparks.get_single_rider_comparison(park)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Single rider fetch error: {exc}") from exc


@router.get("/{park}/status/changes", response_model=ParkStatusChangesResponse, summary="シス調(一時運営中止)・再開の履歴と現在の停止中一覧を取得")
async def get_status_changes(
    park: ParkCode,
    request: Request,
    date: str | None = Query(None, description="対象日 (YYYY-MM-DD, JST)。省略時は本日"),
    limit: int = Query(50, ge=1, le=200),
) -> ParkStatusChangesResponse:
    target_date = date or to_jst_date_str(datetime.now(JST))
    currently_down: list[RefurbishmentItem] = []
    try:
        live_items, _ = await request.app.state.themeparks.fetch_live_attractions(park)
        currently_down = [
            RefurbishmentItem(
                attraction_id=a.attraction_id,
                name_en=a.name_en,
                name_ja=a.name_ja,
                status=a.status,
                last_updated=a.last_updated,
            )
            for a in live_items
            if a.status == "DOWN"
        ]
    except Exception:
        currently_down = []

    raw_events = request.app.state.db.get_status_events(park, business_date=target_date, limit=limit)
    transitions: list[StatusTransitionItem] = []
    for ev in raw_events:
        name_en = ev["attraction_name"]
        name_ja = get_ja_name(name_en)
        prev_st = ev["previous_status"]
        new_st = ev["new_status"]
        dur = ev.get("downtime_minutes")
        if new_st == "DOWN":
            summary = f"{name_ja} が一時運営中止(DOWN)に移行"
        elif prev_st == "DOWN" and new_st == "OPERATING":
            dur_txt = f"（約{dur}分停止）" if dur is not None else ""
            summary = f"{name_ja} が運営再開{dur_txt}"
        else:
            summary = f"{name_ja}: {prev_st} → {new_st}"
        rec_at = str(ev["recorded_at"])
        transitions.append(
            StatusTransitionItem(
                recorded_at_jst=rec_at,
                time_hhmm=rec_at[11:16] if len(rec_at) >= 16 else "",
                attraction_id=ev["attraction_id"],
                name_en=name_en,
                name_ja=name_ja,
                previous_status=prev_st,
                new_status=new_st,
                downtime_minutes=dur,
                summary_ja=summary,
            )
        )

    return ParkStatusChangesResponse(
        park_code=park,
        park_name_ja=PARKS[park].name_ja,
        date=target_date,
        currently_down=currently_down,
        transitions=transitions,
    )


@router.get("/{park}/heatmap", response_model=ParkHeatmapResponse, summary="曜日×時間帯の混雑ヒートマップJSONと狙い目時間帯を取得")
async def get_park_heatmap(
    park: ParkCode,
    request: Request,
    attraction_id: str | None = Query(None, description="特定アトラクションIDで絞り込み（省略時はパーク全体）"),
) -> ParkHeatmapResponse:
    return request.app.state.crowd.get_heatmap(park, attraction_id=attraction_id)


@router.get(
    "/{park}/heatmap.png",
    responses={200: {"content": {"image/png": {}}}},
    summary="曜日×時間帯の混雑ヒートマップをPNG画像で取得",
)
async def get_park_heatmap_png(
    park: ParkCode,
    request: Request,
    attraction_id: str | None = Query(None, description="特定アトラクションIDで絞り込み（省略時はパーク全体）"),
) -> Response:
    heatmap = request.app.state.crowd.get_heatmap(park, attraction_id=attraction_id)
    png_bytes = render_heatmap_png(heatmap)
    return Response(content=png_bytes, media_type="image/png")
