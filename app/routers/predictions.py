"""Wait-time prediction JSON and PNG curve endpoints."""

from __future__ import annotations

from datetime import date as date_type
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request, Response

from app.constants import PARKS
from app.schemas import ParkPredictionResponse
from app.services.charts import render_prediction_curve_png

router = APIRouter(prefix="/api/v1/parks", tags=["Predictions"])

ParkCode = Literal["tdl", "tds"]


@router.get("/{park}/predictions", response_model=ParkPredictionResponse, summary="天気・曜日・履歴から予想される待ち時間を取得")
async def get_wait_time_predictions(
    park: ParkCode,
    request: Request,
    date: date_type | None = Query(None, description="予測対象日 (YYYY-MM-DD)。省略時は本日"),
    hour: int | None = Query(None, ge=9, le=21, description="予測対象時刻 (9〜21時 JST)。省略時は現在時刻"),
    top_n: int = Query(20, ge=1, le=50, description="待ち時間予測の上位N件"),
) -> ParkPredictionResponse:
    try:
        return await request.app.state.predictor.predict_park(
            park,
            target_date=date,
            target_hour_jst=hour,
            top_n=top_n,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Prediction error: {exc}") from exc


@router.get(
    "/{park}/predictions/graph.png",
    responses={200: {"content": {"image/png": {}}}},
    summary="予想待ち時間カーブ（09:00〜21:00）をPNG画像で取得",
)
async def get_prediction_curve_png(
    park: ParkCode,
    request: Request,
    date: date_type | None = Query(None, description="予測対象日 (YYYY-MM-DD)。省略時は本日"),
    top_n: int = Query(5, ge=1, le=8, description="グラフに表示する上位アトラクション数"),
) -> Response:
    try:
        date_str, curves = await request.app.state.predictor.predict_hourly_curves(
            park,
            target_date=date,
            top_n=top_n,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Prediction graph error: {exc}") from exc
    png_bytes = render_prediction_curve_png(PARKS[park].name_ja, date_str, curves)
    return Response(content=png_bytes, media_type="image/png")
