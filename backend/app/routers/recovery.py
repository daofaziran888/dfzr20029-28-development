"""恢复办理接口：凭据核对、两端收据领取、移交与旧凭据交回、调用审计。

所有恢复写接口都只接受凭据定位；即使请求体里夹带 values（登记正文），
台账也只会记录一次「正文重放尝试」，绝不会用浏览器传来的正文建单。
"""
from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.recovery_store import DEMO_CREDENTIAL, body_hash, ledger

router = APIRouter(prefix="/api/recovery", tags=["恢复办理"])


class OnlinePayload(BaseModel):
    online: bool = True


class NotifyPayload(BaseModel):
    end: str = "new"


class ReturnCredentialPayload(BaseModel):
    end: str = "old"


async def _parse_body(request: Request) -> dict[str, Any]:
    raw = await request.body()
    if not raw:
        return {}
    try:
        parsed = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {"_raw": raw.decode("utf-8", "replace")}
    return parsed if isinstance(parsed, dict) else {"_value": parsed}


def _body_audit_fields(body: dict[str, Any]) -> tuple[bool, str | None]:
    values = body.get("values")
    has_body = bool(isinstance(values, dict) and any(str(v).strip() for v in values.values()))
    digest = body_hash(values) if has_body and isinstance(values, dict) else None
    return has_body, digest


@router.get("/demo")
def demo_credential() -> dict[str, str]:
    """返回值班员已领用的演示凭据，便于恢复中心一键进入核对。"""
    case = ledger.get_case(DEMO_CREDENTIAL)
    return {
        "credential": DEMO_CREDENTIAL,
        "module": case["module"] if case else "source",
        "target_path": case["target_path"] if case else "/source",
    }


@router.get("/cases/{credential}")
def get_case(credential: str) -> dict[str, Any]:
    try:
        case = ledger.require_case(credential)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"没有找到凭据 {credential} 对应的恢复单")
    return ledger._public_case(case)  # noqa: SLF001 - 对外视图集中在台账


@router.post("/cases/{credential}/claim/{end}")
async def claim_end(credential: str, end: str, request: Request) -> dict[str, Any]:
    if end not in ("old", "new"):
        raise HTTPException(status_code=404, detail=f"未知恢复端：{end}")
    body = await _parse_body(request)
    has_body, digest = _body_audit_fields(body)
    ledger.audit(
        method="POST",
        path=str(request.url.path),
        end=end,
        has_body=has_body,
        body_sha=digest,
        note="领取一端收据（请求体不应包含登记正文）",
    )
    try:
        result = ledger.claim(credential, end, client_body=body)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"没有找到凭据 {credential} 对应的恢复单")
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return result


@router.post("/cases/{credential}/reconcile")
async def reconcile(credential: str, request: Request) -> dict[str, Any]:
    body = await _parse_body(request)
    has_body, digest = _body_audit_fields(body)
    ledger.audit(
        method="POST",
        path=str(request.url.path),
        has_body=has_body,
        body_sha=digest,
        note="一次点击核对新旧两端，先恢复已具备完整收据的一端",
    )
    try:
        return ledger.reconcile(credential, client_body=body)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"没有找到凭据 {credential} 对应的恢复单")


@router.post("/cases/{credential}/return-credential")
async def return_credential(credential: str, payload: ReturnCredentialPayload) -> dict[str, Any]:
    ledger.audit(
        method="POST",
        path=f"/api/recovery/cases/{credential}/return-credential",
        end=payload.end,
        note="交回旧凭据",
    )
    try:
        return ledger.return_credential(credential, payload.end)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"没有找到凭据 {credential} 对应的恢复单")


# ---------- 场景模拟：旧版受理端 / 新版恢复端分别上线、接手通知迟到 ----------

@router.post("/debug/ends/{end}/online")
def debug_set_online(end: str, payload: OnlinePayload) -> dict[str, Any]:
    if end not in ("old", "new"):
        raise HTTPException(status_code=404, detail=f"未知恢复端：{end}")
    case = ledger.set_end_online(DEMO_CREDENTIAL, end, payload.online)
    return {"ok": True, "end": end, "online": payload.online, "case": ledger._public_case(case)}  # noqa: SLF001


@router.post("/debug/notify")
def debug_deliver_notification(payload: NotifyPayload) -> dict[str, Any]:
    case = ledger.deliver_notification(DEMO_CREDENTIAL, payload.end)
    return {"ok": True, "end": payload.end, "case": ledger._public_case(case)}  # noqa: SLF001
