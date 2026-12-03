"""Wait-time live, history, and PNG graph endpoints."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request, Response

from app.constants import JST, PARKS, get_ja_name
from app.database import to_jst_date_str
from app.schemas import (
    AttractionWaitSeries,
    ParkWaitTimesResponse,
    WaitHistoryPoint,
    WaitHistoryResponse,
)
from app.services.charts import render_wait_history_png

router = APIRouter(prefix="/api/v1/parks", tags=["Wait Times"])

ParkCode = Literal["tdl", "tds"]


def _build_wait_series(
    rows: list[dict],
    *,
    top_n: int | None = None,
) -> list[AttractionWaitSeries]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    names: dict[str, str] = {}
    for row in rows:
        aid = row["attraction_id"]
        grouped[aid].append(row)
        names[aid] = row["attraction_name"]

    series: list[AttractionWaitSeries] = []
    for aid, pts in grouped.items():
        waits = [p["wait_minutes"] for p in pts if p["wait_minutes"] is not None]
        max_wait = max(waits) if waits else None
        avg_wait = round(sum(waits) / len(waits), 1) if waits else None
        name_en = names[aid]
        series.append(
            AttractionWaitSeries(
                attraction_id=aid,
                name_en=name_en,
                name_ja=get_ja_name(name_en),
                max_wait_minutes=max_wait,
                avg_wait_minutes=avg_wait,
                points=[
                    WaitHistoryPoint(
                        recorded_at=p["recorded_at"],
                        time_jst=str(p["recorded_at"])[11:16],
                        status=p["status"],
                        wait_minutes=p["wait_minutes"],
                    )
                    for p in pts
                ],
            )
        )

    series.sort(key=lambda s: (s.max_wait_minutes is None, -(s.max_wait_minutes or 0), s.name_ja))
    if top_n is not None and top_n > 0:
        series = series[:top_n]
    return series


@router.get("/{park}/wait-times", response_model=ParkWaitTimesResponse, summary="現在の待ち時間一覧を取得")
async def get_live_wait_times(
    park: ParkCode,
    request: Request,
    operating_only: bool = Query(False, description="運営中(OPERATING)のアトラクションのみ返す"),
    sort_by: Literal["wait_desc", "wait_asc", "name"] = Query("wait_desc", description="並び順"),
) -> ParkWaitTimesResponse:
    try:
        return await request.app.state.themeparks.get_park_wait_times(
            park, operating_only=operating_only, sort_by=sort_by
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"ThemeParks.wiki API error: {exc}") from exc


@router.get("/{park}/wait-times/history", response_model=WaitHistoryResponse, summary="指定日の待ち時間履歴（グラフ用JSON）を取得")
async def get_wait_time_history(
    park: ParkCode,
    request: Request,
    date: str | None = Query(None, description="対象日 (YYYY-MM-DD, JST)。省略時は本日"),
    attraction_id: str | None = Query(None, description="特定アトラクションIDで絞り込み"),
    top_n: int = Query(10, ge=1, le=50, description="最大待ち時間上位N件を返す"),
) -> WaitHistoryResponse:
    target_date = date or to_jst_date_str(datetime.now(JST))
    rows = request.app.state.db.get_wait_history(park, target_date, attraction_id=attraction_id)
    series = _build_wait_series(rows, top_n=None if attraction_id else top_n)
    return WaitHistoryResponse(
        park_code=park,
        park_name_ja=PARKS[park].name_ja,
        date=target_date,
        total_snapshots=len(rows),
        series=series,
    )


@router.get(
    "/{park}/wait-times/graph.png",
    responses={200: {"content": {"image/png": {}}}},
    summary="待ち時間推移グラフをPNG画像で取得",
)
async def get_wait_time_graph_png(
    park: ParkCode,
    request: Request,
    date: str | None = Query(None, description="対象日 (YYYY-MM-DD, JST)。省略時は本日"),
    attraction_id: str | None = Query(None, description="特定アトラクションIDで絞り込み"),
    top_n: int = Query(6, ge=1, le=10, description="グラフに表示する上位アトラクション数"),
) -> Response:
    target_date = date or to_jst_date_str(datetime.now(JST))
    rows = request.app.state.db.get_wait_history(park, target_date, attraction_id=attraction_id)
    series = _build_wait_series(rows, top_n=None if attraction_id else top_n)
    png_bytes = render_wait_history_png(PARKS[park].name_ja, target_date, series, max_lines=top_n)
    return Response(content=png_bytes, media_type="image/png")
