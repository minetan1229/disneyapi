"""Park crowd score (0-100), bargain attraction ranking, and weekday x hour heatmap analytics."""

from __future__ import annotations

from datetime import datetime

from app.constants import BASELINE_PEAK_WAIT_MINUTES, JST, PARKS, WEEKDAY_JA_LABELS
from app.database import Database
from app.schemas import (
    BargainAttractionItem,
    HeatmapBestWindow,
    HeatmapCell,
    ParkCrowdResponse,
    ParkHeatmapResponse,
)
from app.services.predictor import HOURLY_DEMAND_CURVE, is_weekend_or_holiday
from app.services.themeparks import ThemeParksClient

_WEEKDAY_MULTIPLIERS: dict[int, float] = {
    0: 1.04,  # Mon
    1: 0.94,  # Tue
    2: 0.92,  # Wed
    3: 0.95,  # Thu
    4: 1.05,  # Fri
    5: 1.28,  # Sat
    6: 1.22,  # Sun
}


def _crowd_level_label(score: int) -> str:
    if score <= 25:
        return "空いている"
    if score <= 45:
        return "やや空き"
    if score <= 65:
        return "標準"
    if score <= 82:
        return "混雑"
    return "大混雑"


class CrowdAnalyzer:
    """Computes real-time crowd score, bargain rides, and weekday-hour heatmap."""

    def __init__(self, db: Database, themeparks: ThemeParksClient) -> None:
        self.db = db
        self.themeparks = themeparks

    async def get_crowd_status(self, park_code: str, *, top_n: int = 8) -> ParkCrowdResponse:
        park = PARKS[park_code]
        now_jst = datetime.now(JST)
        items, fetched_at_jst = await self.themeparks.fetch_live_attractions(park_code)

        hour_jst = max(9, min(21, now_jst.hour))
        weekend_flag = is_weekend_or_holiday(now_jst.date())
        day_factor = 1.22 if weekend_flag else 1.0
        time_factor = HOURLY_DEMAND_CURVE.get(hour_jst, 0.85)
        hist_stats = self.db.get_historical_wait_stats(park_code, hour_jst, weekend_flag)

        operating = [x for x in items if x.status == "OPERATING" and x.wait_minutes is not None]
        down_count = sum(1 for x in items if x.status == "DOWN")

        expected_waits: list[float] = []
        actual_waits: list[int] = []
        bargains: list[BargainAttractionItem] = []

        for item in operating:
            assert item.wait_minutes is not None
            baseline_peak = float(BASELINE_PEAK_WAIT_MINUTES.get(item.name_en, 25))
            model_exp = max(5.0, baseline_peak * time_factor * day_factor)
            stat = hist_stats.get(item.attraction_id)
            if stat and stat["sample_count"] >= 3:
                w = min(0.75, stat["sample_count"] / 15.0)
                expected = w * stat["avg_wait"] + (1.0 - w) * model_exp
            else:
                expected = model_exp

            actual_waits.append(item.wait_minutes)
            expected_waits.append(expected)

            savings = int(round(expected - item.wait_minutes))
            if savings >= 5 and expected >= 15:
                discount_pct = round((savings / expected) * 100.0, 1)
                bargains.append(
                    BargainAttractionItem(
                        attraction_id=item.attraction_id,
                        name_en=item.name_en,
                        name_ja=item.name_ja,
                        current_wait_minutes=item.wait_minutes,
                        expected_wait_minutes=int(round(expected)),
                        savings_minutes=savings,
                        discount_pct=discount_pct,
                        recommendation_ja=f"通常予想({int(round(expected))}分)より約{savings}分短く狙い目",
                    )
                )

        if actual_waits and expected_waits:
            avg_actual = round(sum(actual_waits) / len(actual_waits), 1)
            avg_expected = round(sum(expected_waits) / len(expected_waits), 1)
            ratio = avg_actual / max(avg_expected, 10.0)
            # Map ratio 1.0 -> 55 score, 0.5 -> 25, 1.5 -> 85, clamped 0..100
            score = max(0, min(100, int(round(55.0 * ratio))))
        else:
            avg_actual = None
            avg_expected = round(35.0 * time_factor * day_factor, 1)
            score = 0

        bargains.sort(key=lambda b: (-b.savings_minutes, -b.discount_pct, b.name_ja))
        level = _crowd_level_label(score)

        if avg_actual is None:
            summary = f"{park.name_ja}は現在運営中の待ち時間データがありません（閉園時間帯または配信待機中）。"
        else:
            summary = (
                f"{park.name_ja}の現在の混雑度スコアは {score}/100（{level}）。"
                f"平均待ち時間 {avg_actual}分（同時間帯の目安 {avg_expected}分）"
                f"{'・シス調 ' + str(down_count) + '件' if down_count else ''}。"
            )

        return ParkCrowdResponse(
            park_code=park.code,
            park_name_ja=park.name_ja,
            evaluated_at_jst=fetched_at_jst,
            crowd_score=score,
            crowd_level_ja=level,
            operating_count=len(operating),
            down_count=down_count,
            average_wait_minutes=avg_actual,
            expected_average_wait_minutes=avg_expected,
            bargain_attractions=bargains[:top_n],
            summary_ja=summary,
        )

    def get_heatmap(
        self,
        park_code: str,
        *,
        attraction_id: str | None = None,
    ) -> ParkHeatmapResponse:
        park = PARKS[park_code]
        raw_stats = self.db.get_heatmap_stats(park_code, attraction_id=attraction_id)
        total_samples = sum(cnt for _, cnt in raw_stats.values())
        covered_cells = len(raw_stats)

        if covered_cells == 0:
            data_source = "model_estimate"
        elif covered_cells >= 45:
            data_source = "historical"
        else:
            data_source = "hybrid"

        # Base park average wait for model fallback cells (TDL ~42m, TDS ~52m at weekday midday)
        park_base = 52.0 if park_code == "tds" else 42.0

        cells: list[HeatmapCell] = []
        for wd in range(7):
            wd_mult = _WEEKDAY_MULTIPLIERS[wd]
            for hour in range(9, 22):
                stat = raw_stats.get((wd, hour))
                if stat is not None:
                    avg_w, cnt = stat
                    is_est = False
                else:
                    avg_w = round(park_base * HOURLY_DEMAND_CURVE.get(hour, 0.85) * wd_mult, 1)
                    cnt = 0
                    is_est = True
                cells.append(
                    HeatmapCell(
                        weekday_index=wd,
                        weekday_ja=WEEKDAY_JA_LABELS[wd],
                        hour_jst=hour,
                        avg_wait_minutes=round(avg_w, 1),
                        sample_count=cnt,
                        is_estimated=is_est,
                    )
                )

        best_sorted = sorted(cells, key=lambda c: (c.avg_wait_minutes, c.weekday_index, c.hour_jst))
        best_windows = [
            HeatmapBestWindow(
                weekday_ja=c.weekday_ja,
                hour_jst=c.hour_jst,
                time_label=f"{c.weekday_ja}曜 {c.hour_jst:02d}:00",
                avg_wait_minutes=c.avg_wait_minutes,
            )
            for c in best_sorted[:5]
        ]

        return ParkHeatmapResponse(
            park_code=park.code,
            park_name_ja=park.name_ja,
            attraction_id=attraction_id,
            data_source=data_source,
            total_historical_samples=total_samples,
            best_windows=best_windows,
            cells=cells,
        )
