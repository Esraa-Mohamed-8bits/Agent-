"""Access to the demo company's knowledge base (FAQ, policies, demo orders)."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

_KB_PATH = Path(__file__).resolve().parent.parent / "data" / "knowledge_base.json"
_ORDER_ID_RE = re.compile(r"NV[\s\-_]*(\d{5})(?!\d)", re.IGNORECASE)
_EASTERN_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


@lru_cache
def load_knowledge_base(path: str | None = None) -> dict[str, Any]:
    return json.loads(Path(path or _KB_PATH).read_text(encoding="utf-8"))


def knowledge_base_prompt_text(kb: dict[str, Any] | None = None) -> str:
    """Render the KB (without demo orders) as stable text for the cached system prompt."""
    kb = kb or load_knowledge_base()
    company = kb["company"]
    lines = [
        f"{company['name_ar']} ({company['name_en']}): {company['type']}.",
        f"المواعيد: {company['support_hours']}. الفروع: {company['branches']}.",
        f"الدعم: {company['support_email']}، الخط الساخن {company['hotline']}.",
    ]
    lines += [f"- {item['topic']}: {item['answer']}" for item in kb["faq"]]
    lines.append("حالات التحويل لموظف: " + "؛ ".join(kb["escalation_policy"]) + ".")
    return "\n".join(lines)


def normalize_order_id(raw: str) -> str | None:
    """Accept 'NV-10234', 'nv 10234', '10234' or Arabic-Indic digits; return 'NV-10234'."""
    text = raw.translate(_EASTERN_DIGITS).strip()
    match = _ORDER_ID_RE.search(text)
    if match:
        return f"NV-{match.group(1)}"
    digits = re.sub(r"\D", "", text)
    return f"NV-{digits}" if len(digits) == 5 else None


STATUS_PROCESSING = "قيد التجهيز"
STATUS_CANCELLED = "اتلغى"

# Demo-only, per-process changes to the demo orders (cancellations made during calls).
_ORDER_OVERRIDES: dict[str, dict[str, Any]] = {}


def lookup_order(raw_order_id: str, kb: dict[str, Any] | None = None) -> dict[str, Any]:
    kb = kb or load_knowledge_base()
    order_id = normalize_order_id(raw_order_id)
    if order_id is None:
        return {"found": False, "error": "invalid_format", "expected_format": "NV-12345"}
    order = kb["demo_orders"].get(order_id)
    if order is None:
        return {"found": False, "order_id": order_id, "error": "not_found"}
    return {"found": True, "order_id": order_id, **order, **_ORDER_OVERRIDES.get(order_id, {})}


def cancellation_check(raw_order_id: str) -> dict[str, Any]:
    """Whether an order can be cancelled now, per the published policy."""
    order = lookup_order(raw_order_id)
    if not order["found"]:
        return {"cancellable": False, **order}
    if order["status"] == STATUS_PROCESSING:
        return {"cancellable": True, "order_id": order["order_id"], "status": order["status"]}
    reasons = {
        STATUS_CANCELLED: "already_cancelled",
        "اتشحن": "already_shipped_use_return_after_delivery",
        "اتسلم": "already_delivered_use_return_policy",
    }
    return {
        "cancellable": False,
        "order_id": order["order_id"],
        "status": order["status"],
        "reason": reasons.get(order["status"], "not_cancellable"),
    }


def cancel_order(raw_order_id: str) -> dict[str, Any]:
    check = cancellation_check(raw_order_id)
    if not check["cancellable"]:
        return {"status": "rejected", **check}
    order_id = check["order_id"]
    _ORDER_OVERRIDES[order_id] = {
        "status": STATUS_CANCELLED,
        "eta": "الطلب اتلغى، والفلوس بترجع بنفس طريقة الدفع خلال 7 أيام عمل",
    }
    return {"status": "done", "order_id": order_id}


def reset_demo_orders() -> None:
    _ORDER_OVERRIDES.clear()
