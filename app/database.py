"""SQLite persistence for wait-time history, DPA transitions, and weather snapshots."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

SOLD_OUT_STATES = {"FINISHED", "SOLD_OUT", "UNAVAILABLE"}
AVAILABLE_STATES = {"AVAILABLE"}


class Database:
    """Thread-safe lightweight SQLite wrapper for disneyapi."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                PRAGMA journal_mode=WAL;

                CREATE TABLE IF NOT EXISTS wait_time_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    park_code TEXT NOT NULL,
                    business_date TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    hour_jst INTEGER NOT NULL,
                    weekday_jst INTEGER NOT NULL,
                    attraction_id TEXT NOT NULL,
                    attraction_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    wait_minutes INTEGER,
                    weather_code INTEGER,
                    temperature_c REAL,
                    precipitation_mm REAL,
                    wind_speed_ms REAL
                );

                CREATE INDEX IF NOT EXISTS idx_wait_park_date
                    ON wait_time_snapshots (park_code, business_date, recorded_at);
                CREATE INDEX IF NOT EXISTS idx_wait_attr_hour
                    ON wait_time_snapshots (park_code, attraction_id, hour_jst, weekday_jst);

                CREATE TABLE IF NOT EXISTS dpa_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    park_code TEXT NOT NULL,
                    business_date TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    attraction_id TEXT NOT NULL,
                    attraction_name TEXT NOT NULL,
                    state TEXT NOT NULL,
                    price_jpy INTEGER,
                    return_start TEXT,
                    return_end TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_dpa_snap_park_date
                    ON dpa_snapshots (park_code, business_date, recorded_at);

                CREATE TABLE IF NOT EXISTS dpa_daily_status (
                    park_code TEXT NOT NULL,
                    business_date TEXT NOT NULL,
                    attraction_id TEXT NOT NULL,
                    attraction_name TEXT NOT NULL,
                    price_jpy INTEGER,
                    first_seen_at TEXT NOT NULL,
                    first_available_at TEXT,
                    last_available_at TEXT,
                    sold_out_at TEXT,
                    reappeared_at TEXT,
                    latest_state TEXT NOT NULL,
                    latest_return_start TEXT,
                    latest_return_end TEXT,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (park_code, business_date, attraction_id)
                );

                CREATE INDEX IF NOT EXISTS idx_dpa_daily_date
                    ON dpa_daily_status (business_date, park_code);

                CREATE TABLE IF NOT EXISTS weather_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    business_date TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    weather_code INTEGER,
                    temperature_c REAL,
                    apparent_temperature_c REAL,
                    humidity_pct REAL,
                    precipitation_mm REAL,
                    wind_speed_ms REAL
                );

                CREATE INDEX IF NOT EXISTS idx_weather_date
                    ON weather_snapshots (business_date, recorded_at);
                """
            )

    def insert_wait_snapshots(
        self,
        rows: list[dict[str, Any]],
    ) -> int:
        if not rows:
            return 0
        with self.connect() as conn:
            conn.executemany(
                """
                INSERT INTO wait_time_snapshots (
                    park_code, business_date, recorded_at, hour_jst, weekday_jst,
                    attraction_id, attraction_name, status, wait_minutes,
                    weather_code, temperature_c, precipitation_mm, wind_speed_ms
                ) VALUES (
                    :park_code, :business_date, :recorded_at, :hour_jst, :weekday_jst,
                    :attraction_id, :attraction_name, :status, :wait_minutes,
                    :weather_code, :temperature_c, :precipitation_mm, :wind_speed_ms
                )
                """,
                rows,
            )
        return len(rows)

    def insert_weather_snapshot(self, row: dict[str, Any]) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO weather_snapshots (
                    business_date, recorded_at, weather_code, temperature_c,
                    apparent_temperature_c, humidity_pct, precipitation_mm, wind_speed_ms
                ) VALUES (
                    :business_date, :recorded_at, :weather_code, :temperature_c,
                    :apparent_temperature_c, :humidity_pct, :precipitation_mm, :wind_speed_ms
                )
                """,
                row,
            )

    def record_dpa_observations(
        self,
        park_code: str,
        business_date: str,
        recorded_at: str,
        observations: list[dict[str, Any]],
    ) -> int:
        """Record raw DPA snapshots and update per-day sold-out state transitions."""
        if not observations:
            return 0

        with self.connect() as conn:
            for obs in observations:
                state = (obs.get("state") or "UNKNOWN").upper()
                attraction_id = obs["attraction_id"]
                attraction_name = obs["attraction_name"]
                price_jpy = obs.get("price_jpy")
                return_start = obs.get("return_start")
                return_end = obs.get("return_end")

                conn.execute(
                    """
                    INSERT INTO dpa_snapshots (
                        park_code, business_date, recorded_at,
                        attraction_id, attraction_name, state,
                        price_jpy, return_start, return_end
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        park_code,
                        business_date,
                        recorded_at,
                        attraction_id,
                        attraction_name,
                        state,
                        price_jpy,
                        return_start,
                        return_end,
                    ),
                )

                existing = conn.execute(
                    """
                    SELECT * FROM dpa_daily_status
                    WHERE park_code = ? AND business_date = ? AND attraction_id = ?
                    """,
                    (park_code, business_date, attraction_id),
                ).fetchone()

                if existing is None:
                    first_avail = recorded_at if state in AVAILABLE_STATES else None
                    last_avail = recorded_at if state in AVAILABLE_STATES else None
                    sold_out_at = recorded_at if state in SOLD_OUT_STATES else None
                    conn.execute(
                        """
                        INSERT INTO dpa_daily_status (
                            park_code, business_date, attraction_id, attraction_name,
                            price_jpy, first_seen_at, first_available_at, last_available_at,
                            sold_out_at, reappeared_at, latest_state,
                            latest_return_start, latest_return_end, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            park_code,
                            business_date,
                            attraction_id,
                            attraction_name,
                            price_jpy,
                            recorded_at,
                            first_avail,
                            last_avail,
                            sold_out_at,
                            None,
                            state,
                            return_start,
                            return_end,
                            recorded_at,
                        ),
                    )
                else:
                    prev_state = (existing["latest_state"] or "").upper()
                    first_avail = existing["first_available_at"]
                    last_avail = existing["last_available_at"]
                    sold_out_at = existing["sold_out_at"]
                    reappeared_at = existing["reappeared_at"]

                    if state in AVAILABLE_STATES:
                        if first_avail is None:
                            first_avail = recorded_at
                        last_avail = recorded_at
                        # Detect re-release (キャンセル拾い/再販) after a previous sell-out
                        if prev_state in SOLD_OUT_STATES:
                            reappeared_at = recorded_at
                    elif state in SOLD_OUT_STATES:
                        # Record exact transition moment from AVAILABLE -> FINISHED,
                        # or first observed sold-out moment if not yet recorded.
                        if sold_out_at is None or prev_state in AVAILABLE_STATES:
                            sold_out_at = recorded_at

                    conn.execute(
                        """
                        UPDATE dpa_daily_status
                        SET attraction_name = ?,
                            price_jpy = COALESCE(?, price_jpy),
                            first_available_at = ?,
                            last_available_at = ?,
                            sold_out_at = ?,
                            reappeared_at = ?,
                            latest_state = ?,
                            latest_return_start = ?,
                            latest_return_end = ?,
                            updated_at = ?
                        WHERE park_code = ? AND business_date = ? AND attraction_id = ?
                        """,
                        (
                            attraction_name,
                            price_jpy,
                            first_avail,
                            last_avail,
                            sold_out_at,
                            reappeared_at,
                            state,
                            return_start,
                            return_end,
                            recorded_at,
                            park_code,
                            business_date,
                            attraction_id,
                        ),
                    )
        return len(observations)

    def get_wait_history(
        self,
        park_code: str,
        business_date: str,
        attraction_id: str | None = None,
    ) -> list[dict[str, Any]]:
        query = """
            SELECT recorded_at, hour_jst, attraction_id, attraction_name, status, wait_minutes
            FROM wait_time_snapshots
            WHERE park_code = ? AND business_date = ?
        """
        params: list[Any] = [park_code, business_date]
        if attraction_id:
            query += " AND attraction_id = ?"
            params.append(attraction_id)
        query += " ORDER BY recorded_at ASC, attraction_name ASC"

        with self.connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]

    def get_dpa_sold_out_by_date(
        self,
        business_date: str,
        park_code: str | None = None,
    ) -> list[dict[str, Any]]:
        query = """
            SELECT *
            FROM dpa_daily_status
            WHERE business_date = ?
        """
        params: list[Any] = [business_date]
        if park_code:
            query += " AND park_code = ?"
            params.append(park_code)
        query += " ORDER BY CASE WHEN sold_out_at IS NULL THEN 1 ELSE 0 END, sold_out_at ASC, attraction_name ASC"

        with self.connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]

    def get_historical_wait_stats(
        self,
        park_code: str,
        hour_jst: int,
        is_weekend: bool,
    ) -> dict[str, dict[str, Any]]:
        """Return historical mean wait time and sample count per attraction for a park/hour/day-type."""
        weekday_clause = "weekday_jst IN (5, 6)" if is_weekend else "weekday_jst NOT IN (5, 6)"
        query = f"""
            SELECT
                attraction_id,
                attraction_name,
                AVG(wait_minutes) AS avg_wait,
                MIN(wait_minutes) AS min_wait,
                MAX(wait_minutes) AS max_wait,
                COUNT(*) AS sample_count
            FROM wait_time_snapshots
            WHERE park_code = ?
              AND hour_jst = ?
              AND {weekday_clause}
              AND status = 'OPERATING'
              AND wait_minutes IS NOT NULL
            GROUP BY attraction_id, attraction_name
        """
        with self.connect() as conn:
            rows = conn.execute(query, (park_code, hour_jst)).fetchall()
        return {
            r["attraction_id"]: {
                "attraction_name": r["attraction_name"],
                "avg_wait": float(r["avg_wait"]),
                "min_wait": int(r["min_wait"]),
                "max_wait": int(r["max_wait"]),
                "sample_count": int(r["sample_count"]),
            }
            for r in rows
        }

    def get_summary_counts(self) -> dict[str, Any]:
        with self.connect() as conn:
            wait_count = conn.execute("SELECT COUNT(*) FROM wait_time_snapshots").fetchone()[0]
            dpa_count = conn.execute("SELECT COUNT(*) FROM dpa_snapshots").fetchone()[0]
            dpa_days = conn.execute("SELECT COUNT(DISTINCT business_date) FROM dpa_daily_status").fetchone()[0]
            latest_wait = conn.execute("SELECT MAX(recorded_at) FROM wait_time_snapshots").fetchone()[0]
        return {
            "wait_time_snapshots": wait_count,
            "dpa_snapshots": dpa_count,
            "dpa_tracked_days": dpa_days,
            "latest_recorded_at": latest_wait,
        }


def to_jst_date_str(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d")
