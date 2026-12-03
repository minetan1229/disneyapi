"""Optional CLI helper to seed sample yesterday/today snapshots for local demo & chart preview."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta
from pathlib import Path

from app.constants import JST
from app.database import Database, to_jst_date_str


def seed_demo(db_path: str | Path) -> None:
    db = Database(db_path)
    now = datetime.now(JST)
    yesterday = (now - timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
    today = now.replace(hour=9, minute=0, second=0, microsecond=0)

    tdl_rides = [
        ("tdl-beauty", "Enchanted Tale of Beauty and the Beast", 120, 2500, 10, 35),
        ("tdl-baymax", "The Happy Ride with Baymax", 85, 1500, 14, 10),
        ("tdl-splash", "Splash Mountain", 70, 1500, 15, 25),
        ("tdl-pooh", "Pooh's Hunny Hunt", 65, 1500, None, None),
    ]
    tds_rides = [
        ("tds-frozen", "Anna and Elsa's Frozen Journey", 170, 2500, 9, 20),
        ("tds-soaring", "Soaring: Fantastic Flight", 145, 2500, 10, 15),
        ("tds-rapunzel", "Rapunzel's Lantern Festival", 95, 2000, 11, 50),
        ("tds-journey", "Journey to the Center of the Earth", 125, 2000, 14, 45),
    ]

    for base_dt in (yesterday, today):
        b_date = to_jst_date_str(base_dt)
        for step in range(0, 12):  # 09:00 .. 20:00
            ts = base_dt + timedelta(hours=step)
            ts_iso = ts.isoformat(timespec="seconds")
            curve = [0.7, 0.9, 1.0, 0.95, 0.98, 1.02, 1.0, 0.94, 0.88, 0.82, 0.72, 0.55][step]
            for park_code, rides in (("tdl", tdl_rides), ("tds", tds_rides)):
                wait_rows = []
                dpa_obs = []
                for aid, name, peak, price, sell_h, sell_m in rides:
                    wait_rows.append(
                        {
                            "park_code": park_code,
                            "business_date": b_date,
                            "recorded_at": ts_iso,
                            "hour_jst": ts.hour,
                            "weekday_jst": ts.weekday(),
                            "attraction_id": aid,
                            "attraction_name": name,
                            "status": "OPERATING",
                            "wait_minutes": int(round((peak * curve) / 5.0) * 5),
                            "weather_code": 1,
                            "temperature_c": 14.5,
                            "precipitation_mm": 0.0,
                            "wind_speed_ms": 3.5,
                        }
                    )
                    if sell_h is not None and (ts.hour > sell_h or (ts.hour == sell_h and ts.minute >= (sell_m or 0))):
                        state = "FINISHED"
                    else:
                        state = "AVAILABLE"
                    dpa_obs.append(
                        {
                            "attraction_id": aid,
                            "attraction_name": name,
                            "state": state,
                            "price_jpy": price,
                            "return_start": None,
                            "return_end": None,
                        }
                    )
                db.insert_wait_snapshots(wait_rows)
                db.record_dpa_observations(park_code, b_date, ts_iso, dpa_obs)

            # Record exact sell-out minute on yesterday for realistic HH:MM output
            if base_dt == yesterday and step == 0:
                for park_code, rides in (("tdl", tdl_rides), ("tds", tds_rides)):
                    for aid, name, _, price, sell_h, sell_m in rides:
                        if sell_h is not None:
                            exact_ts = base_dt.replace(hour=sell_h, minute=sell_m or 0).isoformat(timespec="seconds")
                            db.record_dpa_observations(
                                park_code,
                                b_date,
                                exact_ts,
                                [
                                    {
                                        "attraction_id": aid,
                                        "attraction_name": name,
                                        "state": "FINISHED",
                                        "price_jpy": price,
                                        "return_start": None,
                                        "return_end": None,
                                    }
                                ],
                            )

    print(f"Seeded demo data into {db_path}: {db.get_summary_counts()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed demo wait-time and DPA data into SQLite.")
    parser.add_argument("--db", default="data/disneyapi.db", help="Target SQLite DB path")
    args = parser.parse_args()
    seed_demo(args.db)
