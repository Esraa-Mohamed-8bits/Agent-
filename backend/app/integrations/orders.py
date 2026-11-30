"""Performs a customer-confirmed order cancellation on the demo order book."""

from __future__ import annotations

from typing import Any

from app.agents.knowledge import cancel_order, lookup_order


class OrderCancellationHandler:
    async def send(self, payload: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
        result = cancel_order(str(payload.get("order_id", "")))
        if result["status"] != "done":
            return {"status": "rejected", "detail": result.get("reason")}
        order = lookup_order(result["order_id"])
        return {
            "status": "done",
            "provider": "demo_orders",
            "message_id": result["order_id"],
            "message_ar": (
                f"تمام، الطلب {result['order_id']} اتلغى. الفلوس هترجع بنفس طريقة الدفع "
                f"({order.get('payment', '')}) خلال 7 أيام عمل. أقدر أساعدك في حاجة تانية؟"
            ),
        }
