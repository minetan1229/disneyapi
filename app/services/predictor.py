"""Explainable wait-time prediction engine combining history, time-of-day, calendar, and weather."""

from __future__ import annotations

from datetime import date, datetime

from app.constants import (
    BASELINE_PEAK_WAIT_MINUTES,
    JST,
    PARKS,
    get_ja_name,
    is_outdoor,
)
from app.database import Database
from app.schemas import (
    AttractionPredictionItem,
    HourlyPredictionPoint,
    ParkPredictionResponse,
    PredictionFactorBreakdown,
    WeatherHourlyPoint,
)
from app.services.themeparks import ThemeParksClient
from app.services.weather import WeatherClient, build_weather_advisory

# Typical Tokyo Disney Resort hourly demand curve (relative to midday peak = 1.0)
HOURLY_DEMAND_CURVE: dict[int, float] = {
    9: 0.72,
    10: 0.90,
    11: 1.00,
    12: 0.96,
    13: 0.98,
    14: 1.02,
    15: 1.00,
    16: 0.94,
    17: 0.88,
    18: 0.84,
    19: 0.76,
    20: 0.62,
    21: 0.45,
}

# Fixed-date Japanese national holidays (month, day) for quick weekend/holiday classification
_FIXED_JP_HOLIDAYS: set[tuple[int, int]] = {
    (1, 1),
    (2, 11),
    (2, 23),
    (4, 29),
    (5, 3),
    (5, 4),
    (5, 5),
    (8, 11),
    (11, 3),
    (11, 23),
}


def is_weekend_or_holiday(target_date: date) -> bool:
    return target_date.weekday() >= 5 or (target_date.month, target_date.day) in _FIXED_JP_HOLIDAYS


def compute_weather_factor(
    weather_point: WeatherHourlyPoint | None,
    *,
    outdoor: bool,
) -> tuple[float, str]:
    """Compute multiplicative weather adjustment and Japanese explanation."""
    if weather_point is None:
        return 1.0, "天気データ未取得のため標準係数(1.0)"

    sev = weather_point.severity
    precip = weather_point.precipitation_mm or 0.0
    wind = weather_point.wind_speed_ms or 0.0
    temp = weather_point.temperature_c

    factor = 1.0
    reasons: list[str] = []

    if sev == "heavy_rain" or precip >= 4.0:
        if outdoor:
            factor *= 0.62
            reasons.append("強い雨により屋外需要低下(-38%)")
        else:
            factor *= 1.12
            reasons.append("強い雨により屋内集中(+12%)")
    elif sev == "rain" or precip >= 1.0:
        if outdoor:
            factor *= 0.78
            reasons.append("雨天により屋外需要低下(-22%)")
        else:
            factor *= 1.08
            reasons.append("雨天により屋内集中(+8%)")
    elif sev == "light_rain" or (weather_point.precipitation_probability_pct or 0) >= 60:
        if outdoor:
            factor *= 0.90
            reasons.append("小雨/降水確率高のため屋外やや減少(-10%)")
        else:
            factor *= 1.04
            reasons.append("小雨傾向のため屋内やや増加(+4%)")
    elif sev == "clear":
        factor *= 1.05
        reasons.append("晴天により来場意欲向上(+5%)")

    if wind >= 10.0 and outdoor:
        factor *= 0.85
        reasons.append(f"強風({wind:.1f}m/s)で屋外減速(-15%)")

    if temp is not None:
        if temp >= 32.0:
            if outdoor:
                factor *= 0.88
                reasons.append(f"猛暑({temp:.1f}℃)で屋外減少(-12%)")
            else:
                factor *= 1.08
                reasons.append(f"猛暑({temp:.1f}℃)で屋内冷房施設へ集中(+8%)")
        elif temp <= 6.0 and outdoor:
            factor *= 0.92
            reasons.append(f"低温({temp:.1f}℃)で屋外やや減少(-8%)")

    if not reasons:
        reasons.append(f"穏やかな天候({weather_point.weather_ja})")

    return round(factor, 3), "・".join(reasons)


def _round_to_5(minutes: float) -> int:
    if minutes <= 5:
        return 5
    return int(round(minutes / 5.0) * 5)


class WaitTimePredictor:
    """Predicts Tokyo Disney Resort attraction wait times using history + weather + calendar."""

    def __init__(
        self,
        db: Database,
        themeparks: ThemeParksClient,
        weather: WeatherClient,
    ) -> None:
        self.db = db
        self.themeparks = themeparks
        self.weather = weather

    async def _get_weather_for(
        self,
        target_date: date,
        target_hour: int,
    ) -> tuple[WeatherHourlyPoint | None, dict[int, WeatherHourlyPoint]]:
        today_jst = datetime.now(JST).date()
        delta_days = (target_date - today_jst).days
        fetch_days = max(2, min(7, delta_days + 1)) if delta_days >= 0 else 2
        weather_resp = await self.weather.get_weather(days=fetch_days)

        date_prefix = target_date.isoformat()
        by_hour: dict[int, WeatherHourlyPoint] = {}
        for h in weather_resp.hourly:
            if h.time_jst.startswith(date_prefix):
                by_hour[h.hour_jst] = h
        return by_hour.get(target_hour), by_hour

    async def predict_park(
        self,
        park_code: str,
        *,
        target_date: date | None = None,
        target_hour_jst: int | None = None,
        top_n: int | None = None,
    ) -> ParkPredictionResponse:
        park = PARKS[park_code]
        now_jst = datetime.now(JST)
        t_date = target_date or now_jst.date()
        t_hour = target_hour_jst if target_hour_jst is not None else max(9, min(21, now_jst.hour))
        t_hour = max(9, min(21, t_hour))

        weekend_flag = is_weekend_or_holiday(t_date)
        day_type_factor = 1.22 if weekend_flag else 1.0
        time_factor = HOURLY_DEMAND_CURVE.get(t_hour, 0.85)

        weather_point, _ = await self._get_weather_for(t_date, t_hour)
        advisory = build_weather_advisory(
            severity=weather_point.severity if weather_point else "unknown",
            precipitation_mm=weather_point.precipitation_mm if weather_point else None,
            precipitation_prob=weather_point.precipitation_probability_pct if weather_point else None,
            wind_speed_ms=weather_point.wind_speed_ms if weather_point else None,
        )

        # Fetch live roster for canonical IDs; fallback cleanly to baseline dict if upstream unavailable
        attractions_roster: list[tuple[str, str]] = []
        try:
            live_items, _ = await self.themeparks.fetch_live_attractions(park_code)
            attractions_roster = [(x.attraction_id, x.name_en) for x in live_items]
        except Exception:
            for idx, name_en in enumerate(BASELINE_PEAK_WAIT_MINUTES.keys()):
                attractions_roster.append((f"baseline-{idx}", name_en))

        hist_stats = self.db.get_historical_wait_stats(park_code, t_hour, weekend_flag)

        predictions: list[AttractionPredictionItem] = []
        for attr_id, name_en in attractions_roster:
            outdoor = is_outdoor(name_en)
            weather_factor, weather_reason = compute_weather_factor(weather_point, outdoor=outdoor)

            baseline_peak = float(BASELINE_PEAK_WAIT_MINUTES.get(name_en, 25))
            model_prior = baseline_peak * time_factor * day_type_factor

            stat = hist_stats.get(attr_id)
            samples = stat["sample_count"] if stat else 0
            # Blend historical empirical average smoothly as samples accumulate (max weight 0.80 at 12+ samples)
            hist_weight = round(min(0.80, samples / 15.0), 2) if samples > 0 else 0.0
            if stat:
                blended_base = hist_weight * stat["avg_wait"] + (1.0 - hist_weight) * model_prior
            else:
                blended_base = model_prior

            predicted_raw = blended_base * weather_factor
            predicted_min = _round_to_5(predicted_raw)

            spread_ratio = 0.12 if samples >= 10 else (0.18 if samples >= 3 else 0.25)
            range_min = max(5, _round_to_5(predicted_raw * (1.0 - spread_ratio)))
            range_max = max(range_min + 5, _round_to_5(predicted_raw * (1.0 + spread_ratio)))

            confidence = "high" if samples >= 10 else ("medium" if samples >= 3 else "low")
            day_label = "土日祝係数(1.22)" if weekend_flag else "平日係数(1.00)"
            explanation = f"{day_label} / 時間帯係数({time_factor:.2f}) / {weather_reason}"

            predictions.append(
                AttractionPredictionItem(
                    attraction_id=attr_id,
                    name_en=name_en,
                    name_ja=get_ja_name(name_en),
                    is_outdoor=outdoor,
                    predicted_wait_minutes=predicted_min,
                    predicted_range_min=range_min,
                    predicted_range_max=range_max,
                    confidence=confidence,
                    factors=PredictionFactorBreakdown(
                        base_wait_minutes=round(blended_base, 1),
                        time_of_day_factor=time_factor,
                        day_type_factor=day_type_factor,
                        weather_factor=weather_factor,
                        historical_samples=samples,
                        historical_weight=hist_weight,
                        explanation_ja=explanation,
                    ),
                )
            )

        predictions.sort(key=lambda x: (-x.predicted_wait_minutes, x.name_ja))
        if top_n is not None and top_n > 0:
            predictions = predictions[:top_n]

        return ParkPredictionResponse(
            park_code=park.code,
            park_name_ja=park.name_ja,
            target_date=t_date.isoformat(),
            target_hour_jst=t_hour,
            is_weekend_or_holiday=weekend_flag,
            weather_summary=weather_point,
            advisory=advisory,
            predictions=predictions,
            model_note=(
                "過去のSQLite蓄積データ（存在する場合）と時間帯カーブ・曜日係数・Open-Meteoの天気予報"
                "（降水量・降水確率・風速・気温および屋内/屋外属性）を組み合わせて算出しています。"
            ),
        )

    async def predict_hourly_curves(
        self,
        park_code: str,
        *,
        target_date: date | None = None,
        top_n: int = 5,
    ) -> tuple[str, list[tuple[str, list[HourlyPredictionPoint]]]]:
        t_date = target_date or datetime.now(JST).date()
        weekend_flag = is_weekend_or_holiday(t_date)
        day_type_factor = 1.22 if weekend_flag else 1.0
        _, weather_by_hour = await self._get_weather_for(t_date, 13)

        # Pick top-N popular attractions at midday
        midday = await self.predict_park(park_code, target_date=t_date, target_hour_jst=13, top_n=top_n)
        curves: list[tuple[str, list[HourlyPredictionPoint]]] = []

        for item in midday.predictions:
            pts: list[HourlyPredictionPoint] = []
            baseline_peak = float(BASELINE_PEAK_WAIT_MINUTES.get(item.name_en, 25))
            for hour in range(9, 22):
                w_pt = weather_by_hour.get(hour)
                w_factor, _ = compute_weather_factor(w_pt, outdoor=item.is_outdoor)
                time_factor = HOURLY_DEMAND_CURVE.get(hour, 0.85)
                hist_stats = self.db.get_historical_wait_stats(park_code, hour, weekend_flag)
                stat = hist_stats.get(item.attraction_id)
                model_prior = baseline_peak * time_factor * day_type_factor
                if stat and stat["sample_count"] > 0:
                    w_hist = min(0.80, stat["sample_count"] / 15.0)
                    base = w_hist * stat["avg_wait"] + (1.0 - w_hist) * model_prior
                else:
                    base = model_prior
                pts.append(
                    HourlyPredictionPoint(
                        hour_jst=hour,
                        time_label=f"{hour:02d}:00",
                        predicted_wait_minutes=_round_to_5(base * w_factor),
                        weather_ja=w_pt.weather_ja if w_pt else None,
                        precipitation_probability_pct=w_pt.precipitation_probability_pct if w_pt else None,
                    )
                )
            curves.append((item.name_ja, pts))

        return t_date.isoformat(), curves
