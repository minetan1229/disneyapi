"""Pydantic v2 response schemas for disneyapi."""

from __future__ import annotations

from pydantic import BaseModel, Field


class DpaDetail(BaseModel):
    state: str = Field(..., description="DPA state (AVAILABLE, FINISHED, TEMP_FULL, etc.)")
    is_available: bool
    price_jpy: int | None = None
    price_formatted: str | None = None
    return_start: str | None = None
    return_end: str | None = None


class AttractionWaitItem(BaseModel):
    attraction_id: str
    name_en: str
    name_ja: str
    status: str
    wait_minutes: int | None = None
    is_outdoor: bool
    single_rider_wait: int | None = None
    dpa: DpaDetail | None = None
    last_updated: str | None = None


class ParkWaitTimesResponse(BaseModel):
    park_code: str
    park_name_ja: str
    park_name_en: str
    fetched_at_jst: str
    operating_count: int
    average_wait_minutes: float | None = None
    attractions: list[AttractionWaitItem]
    attribution: str = "Powered by ThemeParks.wiki"


class WaitHistoryPoint(BaseModel):
    recorded_at: str
    time_jst: str
    status: str
    wait_minutes: int | None = None


class AttractionWaitSeries(BaseModel):
    attraction_id: str
    name_en: str
    name_ja: str
    max_wait_minutes: int | None = None
    avg_wait_minutes: float | None = None
    points: list[WaitHistoryPoint]


class WaitHistoryResponse(BaseModel):
    park_code: str
    park_name_ja: str
    date: str
    total_snapshots: int
    series: list[AttractionWaitSeries]


class DpaAttractionStatus(BaseModel):
    park_code: str
    park_name_ja: str
    attraction_id: str
    name_en: str
    name_ja: str
    attraction_status: str
    wait_minutes: int | None = None
    dpa: DpaDetail
    last_updated: str | None = None


class ParkDpaResponse(BaseModel):
    park_code: str
    park_name_ja: str
    fetched_at_jst: str
    total_dpa_attractions: int
    available_count: int
    sold_out_count: int
    items: list[DpaAttractionStatus]
    attribution: str = "Powered by ThemeParks.wiki"


class DpaSoldOutRecord(BaseModel):
    park_code: str
    park_name_ja: str
    attraction_id: str
    name_en: str
    name_ja: str
    price_jpy: int | None = None
    latest_state: str
    sold_out: bool
    sold_out_at_jst: str | None = None
    sold_out_time_hhmm: str | None = None
    last_available_at_jst: str | None = None
    reappeared_at_jst: str | None = None
    first_seen_at_jst: str
    updated_at_jst: str


class DpaSoldOutResponse(BaseModel):
    date: str
    park_filter: str | None = None
    total_tracked: int
    sold_out_count: int
    records: list[DpaSoldOutRecord]
    note: str | None = None


class WeatherCurrent(BaseModel):
    time_jst: str
    temperature_c: float | None = None
    apparent_temperature_c: float | None = None
    humidity_pct: float | None = None
    precipitation_mm: float | None = None
    wind_speed_ms: float | None = None
    weather_code: int | None = None
    weather_ja: str
    weather_en: str
    severity: str


class WeatherHourlyPoint(BaseModel):
    time_jst: str
    hour_jst: int
    temperature_c: float | None = None
    precipitation_probability_pct: int | None = None
    precipitation_mm: float | None = None
    wind_speed_ms: float | None = None
    weather_code: int | None = None
    weather_ja: str
    severity: str


class WeatherDailyPoint(BaseModel):
    date: str
    weather_code: int | None = None
    weather_ja: str
    severity: str
    temp_max_c: float | None = None
    temp_min_c: float | None = None
    precipitation_probability_max_pct: int | None = None
    precipitation_sum_mm: float | None = None
    wind_speed_max_ms: float | None = None


class ParkWeatherAdvisory(BaseModel):
    rain_impact: str
    wind_impact: str
    crowd_tendency: str
    summary_ja: str


class WeatherResponse(BaseModel):
    location_name: str = "東京ディズニーリゾート（舞浜）"
    latitude: float
    longitude: float
    fetched_at_jst: str
    current: WeatherCurrent
    advisory: ParkWeatherAdvisory
    hourly: list[WeatherHourlyPoint]
    daily: list[WeatherDailyPoint]
    attribution: str = "Weather data by Open-Meteo.com"


class PredictionFactorBreakdown(BaseModel):
    base_wait_minutes: float
    time_of_day_factor: float
    day_type_factor: float
    weather_factor: float
    historical_samples: int
    historical_weight: float
    explanation_ja: str


class AttractionPredictionItem(BaseModel):
    attraction_id: str
    name_en: str
    name_ja: str
    is_outdoor: bool
    predicted_wait_minutes: int
    predicted_range_min: int
    predicted_range_max: int
    confidence: str
    factors: PredictionFactorBreakdown


class HourlyPredictionPoint(BaseModel):
    hour_jst: int
    time_label: str
    predicted_wait_minutes: int
    weather_ja: str | None = None
    precipitation_probability_pct: int | None = None


class ParkPredictionResponse(BaseModel):
    park_code: str
    park_name_ja: str
    target_date: str
    target_hour_jst: int
    is_weekend_or_holiday: bool
    weather_summary: WeatherHourlyPoint | None = None
    advisory: ParkWeatherAdvisory
    predictions: list[AttractionPredictionItem]
    model_note: str


class SyncResultResponse(BaseModel):
    synced_at_jst: str
    business_date: str
    parks_synced: list[str]
    wait_snapshots_saved: int
    dpa_observations_saved: int
    weather_saved: bool
