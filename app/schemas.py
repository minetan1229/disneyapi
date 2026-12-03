"""Pydantic v2 response & request schemas for disneyapi."""

from __future__ import annotations

from typing import Literal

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
    status_transitions_detected: int = 0
    alerts_dispatched: int = 0
    weather_saved: bool


# --- Schedule, Shows & Refurbishments ---


class ParkOperatingHours(BaseModel):
    date: str
    schedule_type: str
    opening_time_jst: str | None = None
    closing_time_jst: str | None = None
    opening_hhmm: str | None = None
    closing_hhmm: str | None = None
    early_close_notice: bool = False


class ShowtimeItem(BaseModel):
    show_id: str
    name_en: str
    name_ja: str
    status: str
    showtimes_jst: list[str]


class RefurbishmentItem(BaseModel):
    attraction_id: str
    name_en: str
    name_ja: str
    status: str
    last_updated: str | None = None


class ParkScheduleResponse(BaseModel):
    park_code: str
    park_name_ja: str
    fetched_at_jst: str
    today_hours: ParkOperatingHours | None = None
    upcoming_hours: list[ParkOperatingHours]
    shows: list[ShowtimeItem]
    down_attractions: list[RefurbishmentItem]
    refurbishment_attractions: list[RefurbishmentItem]
    closed_attractions: list[RefurbishmentItem]
    attribution: str = "Powered by ThemeParks.wiki"


# --- Crowd Score & Bargain Ranking ---


class BargainAttractionItem(BaseModel):
    attraction_id: str
    name_en: str
    name_ja: str
    current_wait_minutes: int
    expected_wait_minutes: int
    savings_minutes: int
    discount_pct: float
    recommendation_ja: str


class ParkCrowdResponse(BaseModel):
    park_code: str
    park_name_ja: str
    evaluated_at_jst: str
    crowd_score: int = Field(..., ge=0, le=100, description="0(ガラガラ)〜100(大混雑)")
    crowd_level_ja: str
    operating_count: int
    down_count: int
    average_wait_minutes: float | None = None
    expected_average_wait_minutes: float
    bargain_attractions: list[BargainAttractionItem]
    summary_ja: str
    attribution: str = "Powered by ThemeParks.wiki"


# --- Single Rider Comparison ---


class SingleRiderItem(BaseModel):
    attraction_id: str
    name_en: str
    name_ja: str
    status: str
    standby_wait_minutes: int | None = None
    single_rider_wait_minutes: int | None = None
    single_rider_active: bool
    time_saved_minutes: int | None = None
    note_ja: str


class ParkSingleRiderResponse(BaseModel):
    park_code: str
    park_name_ja: str
    fetched_at_jst: str
    eligible_count: int
    active_count: int
    items: list[SingleRiderItem]
    attribution: str = "Powered by ThemeParks.wiki"


# --- Status Changes (Downtime / Reopen) ---


class StatusTransitionItem(BaseModel):
    recorded_at_jst: str
    time_hhmm: str
    attraction_id: str
    name_en: str
    name_ja: str
    previous_status: str
    new_status: str
    downtime_minutes: int | None = None
    summary_ja: str


class ParkStatusChangesResponse(BaseModel):
    park_code: str
    park_name_ja: str
    date: str | None = None
    currently_down: list[RefurbishmentItem]
    transitions: list[StatusTransitionItem]


# --- Webhook Alert Rules ---


class AlertRuleCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    park_code: Literal["tdl", "tds", "all"] = "all"
    rule_type: Literal["down_alert", "reopen_alert", "wait_below", "dpa_reappear"]
    attraction_id: str | None = Field(None, description="特定アトラクションID（省略時はパーク全体）")
    threshold_minutes: int | None = Field(None, ge=5, le=240, description="wait_below時のしきい値（分）")
    webhook_url: str = Field(..., min_length=8, description="Discord / Slack / 汎用Webhook URL")
    webhook_type: Literal["generic", "discord", "slack"] = "discord"
    cooldown_minutes: int = Field(30, ge=1, le=1440)


class AlertRuleResponse(BaseModel):
    id: int
    name: str
    park_code: str
    rule_type: str
    attraction_id: str | None = None
    threshold_minutes: int | None = None
    webhook_url: str
    webhook_type: str
    cooldown_minutes: int
    enabled: bool
    last_triggered_at: str | None = None
    created_at: str


class AlertDeliveryResponse(BaseModel):
    id: int
    rule_id: int | None = None
    park_code: str
    attraction_id: str | None = None
    event_type: str
    message: str
    status_code: int | None = None
    success: bool
    delivered_at: str


class WebhookTestRequest(BaseModel):
    webhook_url: str = Field(..., min_length=8)
    webhook_type: Literal["generic", "discord", "slack"] = "discord"
    message: str = "DisneyAPI テスト通知: Webhook連携が正常に動作しています。"


class WebhookTestResponse(BaseModel):
    success: bool
    status_code: int | None = None
    detail: str


# --- Weekday x Hour Heatmap ---


class HeatmapCell(BaseModel):
    weekday_index: int
    weekday_ja: str
    hour_jst: int
    avg_wait_minutes: float
    sample_count: int
    is_estimated: bool


class HeatmapBestWindow(BaseModel):
    weekday_ja: str
    hour_jst: int
    time_label: str
    avg_wait_minutes: float


class ParkHeatmapResponse(BaseModel):
    park_code: str
    park_name_ja: str
    attraction_id: str | None = None
    data_source: Literal["historical", "hybrid", "model_estimate"]
    total_historical_samples: int
    best_windows: list[HeatmapBestWindow]
    cells: list[HeatmapCell]
