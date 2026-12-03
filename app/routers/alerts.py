"""Webhook alert rule CRUD and test dispatch endpoints."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, HTTPException, Query, Request

from app.constants import JST
from app.schemas import (
    AlertDeliveryResponse,
    AlertRuleCreate,
    AlertRuleResponse,
    WebhookTestRequest,
    WebhookTestResponse,
)

router = APIRouter(prefix="/api/v1/alerts", tags=["Alerts & Webhooks"])


@router.get("/rules", response_model=list[AlertRuleResponse], summary="登録済みWebhookアラートルール一覧を取得")
async def list_alert_rules(request: Request) -> list[AlertRuleResponse]:
    rows = request.app.state.db.list_alert_rules()
    return [AlertRuleResponse(**{**r, "enabled": bool(r["enabled"])}) for r in rows]


@router.post("/rules", response_model=AlertRuleResponse, status_code=201, summary="シス調・再開・待ち時間低下・DPA再販のWebhook通知ルールを登録")
async def create_alert_rule(payload: AlertRuleCreate, request: Request) -> AlertRuleResponse:
    if payload.rule_type == "wait_below" and payload.threshold_minutes is None:
        raise HTTPException(status_code=422, detail="wait_below ルールには threshold_minutes が必須です。")
    row = request.app.state.db.create_alert_rule(
        {
            "name": payload.name,
            "park_code": payload.park_code,
            "rule_type": payload.rule_type,
            "attraction_id": payload.attraction_id,
            "threshold_minutes": payload.threshold_minutes,
            "webhook_url": payload.webhook_url,
            "webhook_type": payload.webhook_type,
            "cooldown_minutes": payload.cooldown_minutes,
            "enabled": 1,
            "created_at": datetime.now(JST).isoformat(timespec="seconds"),
        }
    )
    return AlertRuleResponse(**{**row, "enabled": bool(row["enabled"])})


@router.delete("/rules/{rule_id}", summary="Webhookアラートルールを削除")
async def delete_alert_rule(rule_id: int, request: Request) -> dict[str, bool]:
    deleted = request.app.state.db.delete_alert_rule(rule_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Rule {rule_id} not found")
    return {"deleted": True}


@router.get("/history", response_model=list[AlertDeliveryResponse], summary="Webhook通知の送信履歴を取得")
async def list_alert_history(
    request: Request,
    limit: int = Query(50, ge=1, le=200),
) -> list[AlertDeliveryResponse]:
    rows = request.app.state.db.list_alert_deliveries(limit=limit)
    return [AlertDeliveryResponse(**{**r, "success": bool(r["success"])}) for r in rows]


@router.post("/test", response_model=WebhookTestResponse, summary="Webhook URLへテスト通知を送信")
async def test_webhook(payload: WebhookTestRequest, request: Request) -> WebhookTestResponse:
    ok, status_code, detail = await request.app.state.notifier.send_webhook(
        webhook_url=payload.webhook_url,
        webhook_type=payload.webhook_type,
        message=payload.message,
        meta={"event_type": "test"},
    )
    return WebhookTestResponse(success=ok, status_code=status_code, detail=detail)
