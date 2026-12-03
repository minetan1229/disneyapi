"""Webhook notification dispatcher for downtime, reopen, low-wait, and DPA reappearance alerts."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

import httpx

from app.config import Settings
from app.constants import JST, PARKS, get_ja_name
from app.database import Database
from app.schemas import AttractionWaitItem

logger = logging.getLogger(__name__)


def _build_webhook_payload(webhook_type: str, message: str, meta: dict[str, Any]) -> dict[str, Any]:
    wtype = webhook_type.lower()
    if wtype == "discord":
        return {"content": message}
    if wtype == "slack":
        return {"text": message}
    return {"event": meta.get("event_type", "alert"), "message": message, "data": meta}


def _in_cooldown(last_triggered_at: str | None, cooldown_minutes: int, now_dt: datetime) -> bool:
    if not last_triggered_at:
        return False
    try:
        prev = datetime.fromisoformat(last_triggered_at)
        return (now_dt - prev) < timedelta(minutes=cooldown_minutes)
    except ValueError:
        return False


class WebhookNotifier:
    """Evaluates alert rules and dispatches Discord / Slack / generic JSON webhooks."""

    def __init__(
        self,
        db: Database,
        settings: Settings,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.db = db
        self.settings = settings
        self._http_client = http_client

    async def send_webhook(
        self,
        webhook_url: str,
        webhook_type: str,
        message: str,
        meta: dict[str, Any] | None = None,
    ) -> tuple[bool, int | None, str]:
        payload = _build_webhook_payload(webhook_type, message, meta or {})
        headers = {"User-Agent": self.settings.user_agent, "Content-Type": "application/json"}
        try:
            if self._http_client is not None:
                resp = await self._http_client.post(
                    webhook_url, json=payload, headers=headers, timeout=self.settings.http_timeout_seconds
                )
            else:
                async with httpx.AsyncClient(timeout=self.settings.http_timeout_seconds) as client:
                    resp = await client.post(webhook_url, json=payload, headers=headers)
            ok = 200 <= resp.status_code < 300
            return ok, resp.status_code, "ok" if ok else f"HTTP {resp.status_code}"
        except Exception as exc:
            logger.warning("Webhook delivery failed: %s", exc)
            return False, None, str(exc)

    async def evaluate_and_notify(
        self,
        park_code: str,
        recorded_at: str,
        attractions: list[AttractionWaitItem],
        status_events: list[dict[str, Any]],
        dpa_reappeared: list[dict[str, Any]],
    ) -> int:
        rules = self.db.list_alert_rules(enabled_only=True)
        if not rules:
            return 0

        now_dt = datetime.fromisoformat(recorded_at)
        park_ja = PARKS[park_code].name_ja if park_code in PARKS else park_code
        dispatched = 0

        for rule in rules:
            if rule["park_code"] not in {"all", park_code}:
                continue
            if _in_cooldown(rule.get("last_triggered_at"), int(rule.get("cooldown_minutes") or 30), now_dt):
                continue

            rtype = rule["rule_type"]
            target_aid = rule.get("attraction_id")
            matched_messages: list[tuple[str | None, str]] = []

            if rtype == "down_alert":
                for ev in status_events:
                    if ev["new_status"] == "DOWN" and (not target_aid or ev["attraction_id"] == target_aid):
                        name_ja = get_ja_name(ev["attraction_name"])
                        matched_messages.append(
                            (ev["attraction_id"], f"【シス調検知】{park_ja}「{name_ja}」が一時運営中止(DOWN)になりました ({recorded_at[11:16]} JST)")
                        )
            elif rtype == "reopen_alert":
                for ev in status_events:
                    if (
                        ev["previous_status"] == "DOWN"
                        and ev["new_status"] == "OPERATING"
                        and (not target_aid or ev["attraction_id"] == target_aid)
                    ):
                        name_ja = get_ja_name(ev["attraction_name"])
                        dur = f"（停止約{ev['downtime_minutes']}分）" if ev.get("downtime_minutes") is not None else ""
                        matched_messages.append(
                            (ev["attraction_id"], f"【運営再開】{park_ja}「{name_ja}」が再開しました{dur} ({recorded_at[11:16]} JST)")
                        )
            elif rtype == "wait_below":
                threshold = rule.get("threshold_minutes")
                if threshold is not None:
                    for item in attractions:
                        if (
                            item.status == "OPERATING"
                            and item.wait_minutes is not None
                            and item.wait_minutes <= int(threshold)
                            and (not target_aid or item.attraction_id == target_aid)
                        ):
                            matched_messages.append(
                                (
                                    item.attraction_id,
                                    f"【待ち時間アラート】{park_ja}「{item.name_ja}」が現在 {item.wait_minutes}分（しきい値 {threshold}分以下）です",
                                )
                            )
            elif rtype == "dpa_reappear":
                for ev in dpa_reappeared:
                    if not target_aid or ev["attraction_id"] == target_aid:
                        name_ja = get_ja_name(ev["attraction_name"])
                        matched_messages.append(
                            (ev["attraction_id"], f"【DPA再販検知】{park_ja}「{name_ja}」のDPAが再販(AVAILABLE)されました ({recorded_at[11:16]} JST)")
                        )

            if not matched_messages:
                continue

            # Send first matched event per rule per cycle to respect cooldown cleanly
            aid, msg = matched_messages[0]
            ok, status_code, _ = await self.send_webhook(
                webhook_url=rule["webhook_url"],
                webhook_type=rule["webhook_type"],
                message=msg,
                meta={"rule_id": rule["id"], "event_type": rtype, "park_code": park_code, "attraction_id": aid},
            )
            self.db.record_alert_delivery(
                {
                    "rule_id": rule["id"],
                    "park_code": park_code,
                    "attraction_id": aid,
                    "event_type": rtype,
                    "message": msg,
                    "status_code": status_code,
                    "success": 1 if ok else 0,
                    "delivered_at": datetime.now(JST).isoformat(timespec="seconds"),
                }
            )
            self.db.mark_alert_triggered(int(rule["id"]), recorded_at)
            dispatched += 1

        return dispatched
