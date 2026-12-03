"""SQLite persistence for wait-time history, DPA transitions, status events, and webhook alerts."""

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

                CREATE TABLE IF NOT EXISTS attraction_latest_status (
                    park_code TEXT NOT NULL,
                    attraction_id TEXT NOT NULL,
                    attraction_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    changed_at TEXT NOT NULL,
                    PRIMARY KEY (park_code, attraction_id)
                );

                CREATE TABLE IF NOT EXISTS attraction_status_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    park_code TEXT NOT NULL,
                    business_date TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    attraction_id TEXT NOT NULL,
                    attraction_name TEXT NOT NULL,
                    previous_status TEXT NOT NULL,
                    new_status TEXT NOT NULL,
                    downtime_minutes INTEGER
                );

                CREATE INDEX IF NOT EXISTS idx_status_events_park_date
                    ON attraction_status_events (park_code, business_date, recorded_at);

                CREATE TABLE IF NOT EXISTS alert_rules (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    park_code TEXT NOT NULL,
                    rule_type TEXT NOT NULL,
                    attraction_id TEXT,
                    threshold_minutes INTEGER,
                    webhook_url TEXT NOT NULL,
                    webhook_type TEXT NOT NULL DEFAULT 'generic',
                    cooldown_minutes INTEGER NOT NULL DEFAULT 30,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    last_triggered_at TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS alert_deliveries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    rule_id INTEGER,
                    park_code TEXT NOT NULL,
                    attraction_id TEXT,
                    event_type TEXT NOT NULL,
                    message TEXT NOT NULL,
                    status_code INTEGER,
                    success INTEGER NOT NULL,
                    delivered_at TEXT NOT NULL
                );
                """
            )

    def insert_wait_snapshots(self, rows: list[dict[str, Any]]) -> int:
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

    def record_status_transitions(
        self,
        park_code: str,
        business_date: str,
        recorded_at: str,
        observations: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Detect and persist status changes (e.g. OPERATING <-> DOWN) and return transition events."""
        events: list[dict[str, Any]] = []
        if not observations:
            return events

        now_dt = datetime.fromisoformat(recorded_at)
        with self.connect() as conn:
            for obs in observations:
                aid = obs["attraction_id"]
                name = obs["attraction_name"]
                new_status = str(obs["status"]).upper()

                prev = conn.execute(
                    """
                    SELECT status, changed_at FROM attraction_latest_status
                    WHERE park_code = ? AND attraction_id = ?
                    """,
                    (park_code, aid),
                ).fetchone()

                if prev is None:
                    conn.execute(
                        """
                        INSERT INTO attraction_latest_status (
                            park_code, attraction_id, attraction_name, status, changed_at
                        ) VALUES (?, ?, ?, ?, ?)
                        """,
                        (park_code, aid, name, new_status, recorded_at),
                    )
                    continue

                prev_status = str(prev["status"]).upper()
                if prev_status == new_status:
                    continue

                downtime_minutes: int | None = None
                if prev_status == "DOWN" and new_status == "OPERATING":
                    try:
                        prev_dt = datetime.fromisoformat(prev["changed_at"])
                        downtime_minutes = max(0, int((now_dt - prev_dt).total_seconds() // 60))
                    except ValueError:
                        downtime_minutes = None

                conn.execute(
                    """
                    UPDATE attraction_latest_status
                    SET attraction_name = ?, status = ?, changed_at = ?
                    WHERE park_code = ? AND attraction_id = ?
                    """,
                    (name, new_status, recorded_at, park_code, aid),
                )
                conn.execute(
                    """
                    INSERT INTO attraction_status_events (
                        park_code, business_date, recorded_at, attraction_id,
                        attraction_name, previous_status, new_status, downtime_minutes
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (park_code, business_date, recorded_at, aid, name, prev_status, new_status, downtime_minutes),
                )
                events.append(
                    {
                        "park_code": park_code,
                        "business_date": business_date,
                        "recorded_at": recorded_at,
                        "attraction_id": aid,
                        "attraction_name": name,
                        "previous_status": prev_status,
                        "new_status": new_status,
                        "downtime_minutes": downtime_minutes,
                    }
                )
        return events

    def get_status_events(
        self,
        park_code: str,
        business_date: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        query = "SELECT * FROM attraction_status_events WHERE park_code = ?"
        params: list[Any] = [park_code]
        if business_date:
            query += " AND business_date = ?"
            params.append(business_date)
        query += " ORDER BY recorded_at DESC, id DESC LIMIT ?"
        params.append(limit)
        with self.connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]

    def record_dpa_observations(
        self,
        park_code: str,
        business_date: str,
        recorded_at: str,
        observations: list[dict[str, Any]],
    ) -> tuple[int, list[dict[str, Any]]]:
        """Record raw DPA snapshots, update per-day sold-out transitions, and return reappeared items."""
        reappeared_events: list[dict[str, Any]] = []
        if not observations:
            return 0, reappeared_events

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
                        if prev_state in SOLD_OUT_STATES:
                            reappeared_at = recorded_at
                            reappeared_events.append(
                                {
                                    "park_code": park_code,
                                    "attraction_id": attraction_id,
                                    "attraction_name": attraction_name,
                                    "price_jpy": price_jpy or existing["price_jpy"],
                                    "recorded_at": recorded_at,
                                }
                            )
                    elif state in SOLD_OUT_STATES:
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
        return len(observations), reappeared_events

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
        query = "SELECT * FROM dpa_daily_status WHERE business_date = ?"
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

    def get_heatmap_stats(
        self,
        park_code: str,
        attraction_id: str | None = None,
    ) -> dict[tuple[int, int], tuple[float, int]]:
        """Return {(weekday_jst, hour_jst): (avg_wait_minutes, sample_count)}."""
        query = """
            SELECT weekday_jst, hour_jst, AVG(wait_minutes) AS avg_wait, COUNT(*) AS cnt
            FROM wait_time_snapshots
            WHERE park_code = ?
              AND status = 'OPERATING'
              AND wait_minutes IS NOT NULL
              AND hour_jst BETWEEN 9 AND 21
        """
        params: list[Any] = [park_code]
        if attraction_id:
            query += " AND attraction_id = ?"
            params.append(attraction_id)
        query += " GROUP BY weekday_jst, hour_jst"

        with self.connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return {
            (int(r["weekday_jst"]), int(r["hour_jst"])): (float(r["avg_wait"]), int(r["cnt"]))
            for r in rows
        }

    # --- Alert rules & deliveries ---

    def create_alert_rule(self, rule: dict[str, Any]) -> dict[str, Any]:
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO alert_rules (
                    name, park_code, rule_type, attraction_id, threshold_minutes,
                    webhook_url, webhook_type, cooldown_minutes, enabled, created_at
                ) VALUES (
                    :name, :park_code, :rule_type, :attraction_id, :threshold_minutes,
                    :webhook_url, :webhook_type, :cooldown_minutes, :enabled, :created_at
                )
                """,
                rule,
            )
            rule_id = cur.lastrowid
            row = conn.execute("SELECT * FROM alert_rules WHERE id = ?", (rule_id,)).fetchone()
        return dict(row)

    def list_alert_rules(self, *, enabled_only: bool = False) -> list[dict[str, Any]]:
        query = "SELECT * FROM alert_rules"
        if enabled_only:
            query += " WHERE enabled = 1"
        query += " ORDER BY id DESC"
        with self.connect() as conn:
            rows = conn.execute(query).fetchall()
        return [dict(r) for r in rows]

    def delete_alert_rule(self, rule_id: int) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM alert_rules WHERE id = ?", (rule_id,))
        return cur.rowcount > 0

    def mark_alert_triggered(self, rule_id: int, triggered_at: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE alert_rules SET last_triggered_at = ? WHERE id = ?",
                (triggered_at, rule_id),
            )

    def record_alert_delivery(self, delivery: dict[str, Any]) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO alert_deliveries (
                    rule_id, park_code, attraction_id, event_type,
                    message, status_code, success, delivered_at
                ) VALUES (
                    :rule_id, :park_code, :attraction_id, :event_type,
                    :message, :status_code, :success, :delivered_at
                )
                """,
                delivery,
            )

    def list_alert_deliveries(self, limit: int = 50) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM alert_deliveries ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_summary_counts(self) -> dict[str, Any]:
        with self.connect() as conn:
            wait_count = conn.execute("SELECT COUNT(*) FROM wait_time_snapshots").fetchone()[0]
            dpa_count = conn.execute("SELECT COUNT(*) FROM dpa_snapshots").fetchone()[0]
            dpa_days = conn.execute("SELECT COUNT(DISTINCT business_date) FROM dpa_daily_status").fetchone()[0]
            status_events = conn.execute("SELECT COUNT(*) FROM attraction_status_events").fetchone()[0]
            alert_rules = conn.execute("SELECT COUNT(*) FROM alert_rules WHERE enabled = 1").fetchone()[0]
            latest_wait = conn.execute("SELECT MAX(recorded_at) FROM wait_time_snapshots").fetchone()[0]
        return {
            "wait_time_snapshots": wait_count,
            "dpa_snapshots": dpa_count,
            "dpa_tracked_days": dpa_days,
            "status_change_events": status_events,
            "active_alert_rules": alert_rules,
            "latest_recorded_at": latest_wait,
        }


def to_jst_date_str(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d")
