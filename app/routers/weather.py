"""Maihama / Tokyo Disney Resort weather endpoint."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request

from app.schemas import WeatherResponse

router = APIRouter(prefix="/api/v1", tags=["Weather"])


@router.get("/weather", response_model=WeatherResponse, summary="東京ディズニーリゾート（舞浜）の天気・予報を取得")
async def get_resort_weather(
    request: Request,
    days: int = Query(3, ge=1, le=7, description="予報日数 (1〜7日)"),
) -> WeatherResponse:
    try:
        return await request.app.state.weather.get_weather(days=days)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Open-Meteo API error: {exc}") from exc
