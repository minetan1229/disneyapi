"""Async Open-Meteo weather client for Maihama / Tokyo Disney Resort."""

from __future__ import annotations

import time
from datetime import datetime
from typing import Any

import httpx

from app.config import Settings
from app.constants import JST, PARKS, decode_wmo_code
from app.schemas import (
    ParkWeatherAdvisory,
    WeatherCurrent,
    WeatherDailyPoint,
    WeatherHourlyPoint,
    WeatherResponse,
)


def build_weather_advisory(
    severity: str,
    precipitation_mm: float | None,
    precipitation_prob: int | None,
    wind_speed_ms: float | None,
) -> ParkWeatherAdvisory:
    rain_mm = precipitation_mm or 0.0
    rain_prob = precipitation_prob or 0
    wind = wind_speed_ms or 0.0

    if severity == "heavy_rain" or rain_mm >= 4.0:
        rain_impact = "high"
        crowd_tendency = "屋内アトラクション集中・屋外系は待ち時間減少傾向"
    elif severity in {"rain", "light_rain"} or rain_mm >= 0.5 or rain_prob >= 60:
        rain_impact = "moderate"
        crowd_tendency = "屋内施設がやや混雑・屋外コースター系はやや緩和"
    else:
        rain_impact = "low"
        crowd_tendency = "通常通りの混雑傾向（好天時は屋外人気施設も高稼働）"

    if wind >= 10.0:
        wind_impact = "high"
    elif wind >= 6.5:
        wind_impact = "moderate"
    else:
        wind_impact = "low"

    notes: list[str] = []
    if rain_impact == "high":
        notes.append("強い雨予報のため屋外アトラクションの待ち時間は短め、屋内人気施設は混雑しやすい見込みです。")
    elif rain_impact == "moderate":
        notes.append("雨具推奨。屋内施設への分散が見込まれます。")
    else:
        notes.append("降水リスクは低めです。")

    if wind_impact == "high":
        notes.append(f"強風（約{wind:.1f}m/s）のため海沿いエリアのパレード・ショーや一部屋外施設に影響が出る可能性があります。")
    elif wind_impact == "moderate":
        notes.append(f"やや風が強め（約{wind:.1f}m/s）です。")

    return ParkWeatherAdvisory(
        rain_impact=rain_impact,
        wind_impact=wind_impact,
        crowd_tendency=crowd_tendency,
        summary_ja=" ".join(notes),
    )


class WeatherClient:
    """Fetches and caches Maihama (Tokyo Disney Resort) weather from Open-Meteo."""

    def __init__(self, settings: Settings, http_client: httpx.AsyncClient | None = None) -> None:
        self.settings = settings
        self._http_client = http_client
        self._cache: dict[int, tuple[float, WeatherResponse]] = {}

    async def _get_json(self, url: str, params: dict[str, Any]) -> dict[str, Any]:
        headers = {"User-Agent": self.settings.user_agent, "Accept": "application/json"}
        if self._http_client is not None:
            resp = await self._http_client.get(
                url, params=params, headers=headers, timeout=self.settings.http_timeout_seconds
            )
            resp.raise_for_status()
            return resp.json()
        async with httpx.AsyncClient(timeout=self.settings.http_timeout_seconds) as client:
            resp = await client.get(url, params=params, headers=headers)
            resp.raise_for_status()
            return resp.json()

    async def get_weather(self, *, days: int = 3, bypass_cache: bool = False) -> WeatherResponse:
        days = max(1, min(days, 7))
        now_mono = time.monotonic()
        if not bypass_cache and days in self._cache:
            cached_at, cached_resp = self._cache[days]
            if now_mono - cached_at < self.settings.weather_cache_ttl_seconds:
                return cached_resp

        tdl = PARKS["tdl"]
        url = f"{self.settings.open_meteo_base_url.rstrip('/')}/forecast"
        params = {
            "latitude": tdl.latitude,
            "longitude": tdl.longitude,
            "current": (
                "temperature_2m,relative_humidity_2m,apparent_temperature,"
                "precipitation,weather_code,wind_speed_10m"
            ),
            "hourly": (
                "temperature_2m,precipitation_probability,precipitation,"
                "weather_code,wind_speed_10m"
            ),
            "daily": (
                "weather_code,temperature_2m_max,temperature_2m_min,"
                "precipitation_probability_max,precipitation_sum,wind_speed_10m_max"
            ),
            "wind_speed_unit": "ms",
            "timezone": "Asia/Tokyo",
            "forecast_days": days,
        }
        data = await self._get_json(url, params)

        cur_raw = data.get("current") or {}
        cur_code = cur_raw.get("weather_code")
        cur_ja, cur_en, cur_sev = decode_wmo_code(cur_code)
        current = WeatherCurrent(
            time_jst=str(cur_raw.get("time") or datetime.now(JST).isoformat(timespec="minutes")),
            temperature_c=cur_raw.get("temperature_2m"),
            apparent_temperature_c=cur_raw.get("apparent_temperature"),
            humidity_pct=cur_raw.get("relative_humidity_2m"),
            precipitation_mm=cur_raw.get("precipitation"),
            wind_speed_ms=cur_raw.get("wind_speed_10m"),
            weather_code=cur_code,
            weather_ja=cur_ja,
            weather_en=cur_en,
            severity=cur_sev,
        )

        hourly_raw = data.get("hourly") or {}
        h_times = hourly_raw.get("time") or []
        h_temps = hourly_raw.get("temperature_2m") or []
        h_probs = hourly_raw.get("precipitation_probability") or []
        h_precs = hourly_raw.get("precipitation") or []
        h_codes = hourly_raw.get("weather_code") or []
        h_winds = hourly_raw.get("wind_speed_10m") or []

        hourly: list[WeatherHourlyPoint] = []
        for idx, t_str in enumerate(h_times):
            code = h_codes[idx] if idx < len(h_codes) else None
            w_ja, _, sev = decode_wmo_code(code)
            hour_val = int(str(t_str)[11:13]) if len(str(t_str)) >= 13 else 0
            hourly.append(
                WeatherHourlyPoint(
                    time_jst=str(t_str),
                    hour_jst=hour_val,
                    temperature_c=h_temps[idx] if idx < len(h_temps) else None,
                    precipitation_probability_pct=int(h_probs[idx]) if idx < len(h_probs) and h_probs[idx] is not None else None,
                    precipitation_mm=h_precs[idx] if idx < len(h_precs) else None,
                    wind_speed_ms=h_winds[idx] if idx < len(h_winds) else None,
                    weather_code=code,
                    weather_ja=w_ja,
                    severity=sev,
                )
            )

        daily_raw = data.get("daily") or {}
        d_times = daily_raw.get("time") or []
        d_codes = daily_raw.get("weather_code") or []
        d_tmax = daily_raw.get("temperature_2m_max") or []
        d_tmin = daily_raw.get("temperature_2m_min") or []
        d_prob = daily_raw.get("precipitation_probability_max") or []
        d_psum = daily_raw.get("precipitation_sum") or []
        d_wmax = daily_raw.get("wind_speed_10m_max") or []

        daily: list[WeatherDailyPoint] = []
        for idx, d_str in enumerate(d_times):
            code = d_codes[idx] if idx < len(d_codes) else None
            w_ja, _, sev = decode_wmo_code(code)
            daily.append(
                WeatherDailyPoint(
                    date=str(d_str),
                    weather_code=code,
                    weather_ja=w_ja,
                    severity=sev,
                    temp_max_c=d_tmax[idx] if idx < len(d_tmax) else None,
                    temp_min_c=d_tmin[idx] if idx < len(d_tmin) else None,
                    precipitation_probability_max_pct=int(d_prob[idx]) if idx < len(d_prob) and d_prob[idx] is not None else None,
                    precipitation_sum_mm=d_psum[idx] if idx < len(d_psum) else None,
                    wind_speed_max_ms=d_wmax[idx] if idx < len(d_wmax) else None,
                )
            )

        today_prob = daily[0].precipitation_probability_max_pct if daily else None
        advisory = build_weather_advisory(
            severity=current.severity,
            precipitation_mm=current.precipitation_mm,
            precipitation_prob=today_prob,
            wind_speed_ms=current.wind_speed_ms,
        )

        response = WeatherResponse(
            latitude=tdl.latitude,
            longitude=tdl.longitude,
            fetched_at_jst=datetime.now(JST).isoformat(timespec="seconds"),
            current=current,
            advisory=advisory,
            hourly=hourly,
            daily=daily,
        )
        self._cache[days] = (now_mono, response)
        return response
