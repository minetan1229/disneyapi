"""Matplotlib PNG chart rendering for wait-time history, predictions, and weekday-hour heatmaps."""

from __future__ import annotations

import io
from datetime import datetime

import matplotlib

matplotlib.use("Agg")

import matplotlib.dates as mdates  # noqa: E402
import matplotlib.font_manager as fm  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from app.constants import JST, WEEKDAY_JA_LABELS  # noqa: E402
from app.schemas import AttractionWaitSeries, HourlyPredictionPoint, ParkHeatmapResponse  # noqa: E402

_JP_FONT_CANDIDATES = [
    "Noto Sans CJK JP",
    "Noto Serif CJK JP",
    "IPAexGothic",
    "IPAGothic",
    "Hiragino Sans",
    "Yu Gothic",
    "Meiryo",
]


def _configure_japanese_font() -> None:
    installed = {f.name for f in fm.fontManager.ttflist}
    for candidate in _JP_FONT_CANDIDATES:
        if candidate in installed:
            plt.rcParams["font.family"] = candidate
            break
    plt.rcParams["axes.unicode_minus"] = False


_configure_japanese_font()

_PALETTE = [
    "#2563EB",
    "#E11D48",
    "#059669",
    "#D97706",
    "#7C3AED",
    "#0891B2",
    "#DB2777",
    "#4F46E5",
]


def render_wait_history_png(
    park_name_ja: str,
    business_date: str,
    series: list[AttractionWaitSeries],
    *,
    max_lines: int = 6,
) -> bytes:
    """Render a clean PNG time-series graph of attraction wait times."""
    fig, ax = plt.subplots(figsize=(10.5, 5.4), dpi=150)
    fig.patch.set_facecolor("#FFFFFF")
    ax.set_facecolor("#F8FAFC")

    plotted = 0
    for idx, s in enumerate(series[:max_lines]):
        xs: list[datetime] = []
        ys: list[int] = []
        for p in s.points:
            if p.wait_minutes is None:
                continue
            try:
                xs.append(datetime.fromisoformat(p.recorded_at))
                ys.append(p.wait_minutes)
            except ValueError:
                continue
        if not xs:
            continue
        color = _PALETTE[idx % len(_PALETTE)]
        ax.plot(xs, ys, marker="o", markersize=3.5, linewidth=2.2, label=s.name_ja, color=color)
        plotted += 1

    ax.set_title(f"{park_name_ja} 待ち時間推移 ({business_date})", fontsize=13.5, fontweight="bold", pad=12)
    ax.set_xlabel("時刻 (JST)", fontsize=10.5)
    ax.set_ylabel("待ち時間 (分)", fontsize=10.5)
    ax.grid(True, linestyle="--", alpha=0.35, color="#94A3B8")

    if plotted == 0:
        ax.text(
            0.5,
            0.5,
            "指定日の待ち時間履歴データがまだありません\n(POST /api/v1/collector/sync または定期収集後に表示されます)",
            ha="center",
            va="center",
            transform=ax.transAxes,
            fontsize=11,
            color="#475569",
        )
        ax.set_xticks([])
        ax.set_yticks([])
    else:
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M", tz=JST))
        fig.autofmt_xdate(rotation=30)
        ax.set_ylim(bottom=0)
        ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1.0), frameon=True, fontsize=8.8)

    fig.text(0.99, 0.01, "Powered by ThemeParks.wiki | disneyapi", ha="right", fontsize=8, color="#64748B")
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    return buf.getvalue()


def render_prediction_curve_png(
    park_name_ja: str,
    target_date: str,
    curves: list[tuple[str, list[HourlyPredictionPoint]]],
) -> bytes:
    """Render predicted wait-time curves (09:00-21:00 JST) as a PNG image."""
    fig, ax = plt.subplots(figsize=(10.5, 5.4), dpi=150)
    fig.patch.set_facecolor("#FFFFFF")
    ax.set_facecolor("#F8FAFC")

    for idx, (label, points) in enumerate(curves[:6]):
        xs = [p.hour_jst for p in points]
        ys = [p.predicted_wait_minutes for p in points]
        color = _PALETTE[idx % len(_PALETTE)]
        ax.plot(xs, ys, marker="o", markersize=4.2, linewidth=2.3, label=label, color=color)

    ax.set_title(f"{park_name_ja} 予想待ち時間カーブ ({target_date})", fontsize=13.5, fontweight="bold", pad=12)
    ax.set_xlabel("時刻 (JST)", fontsize=10.5)
    ax.set_ylabel("予想待ち時間 (分)", fontsize=10.5)
    ax.set_xticks(list(range(9, 22)))
    ax.set_xticklabels([f"{h:02d}:00" for h in range(9, 22)], rotation=30)
    ax.set_ylim(bottom=0)
    ax.grid(True, linestyle="--", alpha=0.35, color="#94A3B8")
    if curves:
        ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1.0), frameon=True, fontsize=8.8)

    fig.text(
        0.99,
        0.01,
        "Weather by Open-Meteo.com | Baseline/Live by ThemeParks.wiki | disneyapi",
        ha="right",
        fontsize=8,
        color="#64748B",
    )
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    return buf.getvalue()


def render_heatmap_png(heatmap: ParkHeatmapResponse) -> bytes:
    """Render a 7x13 (Mon-Sun x 09:00-21:00 JST) crowd heatmap PNG."""
    matrix = np.zeros((7, 13), dtype=float)
    for cell in heatmap.cells:
        if 0 <= cell.weekday_index < 7 and 9 <= cell.hour_jst <= 21:
            matrix[cell.weekday_index, cell.hour_jst - 9] = cell.avg_wait_minutes

    fig, ax = plt.subplots(figsize=(11.0, 5.2), dpi=150)
    fig.patch.set_facecolor("#FFFFFF")

    im = ax.imshow(matrix, cmap="YlOrRd", aspect="auto")
    cbar = fig.colorbar(im, ax=ax, pad=0.02)
    cbar.set_label("平均待ち時間 (分)", fontsize=10)

    ax.set_xticks(range(13))
    ax.set_xticklabels([f"{h:02d}:00" for h in range(9, 22)], fontsize=9.2)
    ax.set_yticks(range(7))
    ax.set_yticklabels([f"{d}曜" for d in WEEKDAY_JA_LABELS], fontsize=10)

    source_labels = {
        "historical": "実測履歴ベース",
        "hybrid": "実測履歴 + モデル補完",
        "model_estimate": "モデル推定（履歴蓄積前）",
    }
    subtitle = source_labels.get(heatmap.data_source, heatmap.data_source)
    ax.set_title(
        f"{heatmap.park_name_ja} 曜日×時間帯 混雑ヒートマップ（{subtitle}）",
        fontsize=13,
        fontweight="bold",
        pad=12,
    )
    ax.set_xlabel("時刻 (JST)", fontsize=10.5)
    ax.set_ylabel("曜日", fontsize=10.5)

    vmax = float(matrix.max()) if matrix.size else 1.0
    vmin = float(matrix.min()) if matrix.size else 0.0
    threshold = vmin + (vmax - vmin) * 0.58

    for r in range(7):
        for c in range(13):
            val = matrix[r, c]
            txt_color = "#FFFFFF" if val >= threshold else "#1E293B"
            ax.text(c, r, f"{int(round(val))}", ha="center", va="center", color=txt_color, fontsize=8.8, fontweight="bold")

    fig.text(
        0.99,
        0.01,
        f"Samples: {heatmap.total_historical_samples} | Powered by ThemeParks.wiki | disneyapi",
        ha="right",
        fontsize=8,
        color="#64748B",
    )
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    return buf.getvalue()
