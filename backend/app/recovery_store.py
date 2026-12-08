"""恢复办理台账：登记凭据、新旧两端收据、移交与旧凭据交回、调用审计。

设计要点：
- 凭据代表一张「已经领用」的新登记凭据，登记正文保存在服务端台账里；
  浏览器恢复时只传凭据，不再传登记正文（见 routers/recovery.py 的审计）。
- 旧版受理端（old）与新版恢复端（new）各自有在线状态与完整收据，
  可以分别上线、收据分别齐备；任一端先齐备即可先恢复一段可用办理。
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.services import service_for

DEFAULT_DB = Path(__file__).resolve().parents[1] / "runtime" / "recovery.sqlite3"

DEMO_CREDENTIAL = "RC-20261208-SOURCE-001"

# 值班员手里那张已领用凭据对应的登记正文（脚本中断前已在某一端完成受理）。
DEMO_REGISTRATION_VALUES: dict[str, str] = {
    "源名称": "应急恢复信息源",
    "源类型": "应急通道",
    "URL": "https://recovery.example.cn/source",
    "采集频率": "每10分钟",
    "负责人": "值班员·林舟",
    "是否启用": "是",
    "备注": "生产脚本 404 期间凭已领用登记凭据恢复的信息源",
}


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S")


def body_hash(values: dict[str, Any]) -> str:
    encoded = json.dumps(values, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _seed_case() -> dict[str, Any]:
    values = dict(DEMO_REGISTRATION_VALUES)
    digest = body_hash(values)
    return {
        "credential": DEMO_CREDENTIAL,
        "status": "waiting",
        "module": "source",
        "module_name": "信息源管理",
        "target_path": "/source",
        "entity": "信息源",
        "claimed_at": "2026-12-08 21:40:00",  # 凭据已领用
        "body_sha256": digest,
        "body_fields": list(values.keys()),
        "ready": False,
        "restored_entry": None,
        "handover_done": False,
        "old_credential_returned": False,
        "browser_body_replays": 0,
        "registration": {"values": values},
        "ends": {
            "old": {
                "key": "old",
                "name": "旧版受理端",
                "kind": "legacy-acceptance",
                "online": True,
                "notification_delivered": True,
                "credential_held": True,
                "credential_return_required": True,
                "credential_returned": False,
                "handed_over": False,
                # 旧端先具备完整收据：原登记已被旧版受理端完整受理。
                "receipt": {
                    "receipt_no": "OLD-RCPT-20261208-0001",
                    "complete": True,
                    "issued_at": "2026-12-08 21:42:10",
                    "module": "source",
                    "record_id": None,
                    "note": "旧版受理端完整收据",
                },
                "claimed": False,
                "claimed_at": None,
            },
            "new": {
                "key": "new",
                "name": "新版恢复端",
                "kind": "new-recovery",
                # 新版恢复端稍后才上线，接手通知可能迟到。
                "online": False,
                "notification_delivered": False,
                "credential_held": False,
                "credential_return_required": False,
                "credential_returned": False,
                "handed_over": False,
                "receipt": None,
                "claimed": False,
                "claimed_at": None,
            },
        },
    }


class RecoveryLedger:
    def __init__(self, path: Path | None = None):
        self.path = Path(os.environ.get("RECOVERY_DB", str(path or DEFAULT_DB)))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        with closing(self.connect()) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS recovery_cases ("
                "credential TEXT PRIMARY KEY, payload TEXT NOT NULL)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS recovery_audit ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, "
                "method TEXT NOT NULL, path TEXT NOT NULL, end_key TEXT, "
                "has_body INTEGER NOT NULL, body_sha256 TEXT, note TEXT NOT NULL)"
            )
            db.execute(
                "INSERT OR IGNORE INTO recovery_cases (credential, payload) VALUES (?,?)",
                (DEMO_CREDENTIAL, json.dumps(_seed_case(), ensure_ascii=False)),
            )

    def connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=10)

    # ---------- 台账读写 ----------

    def get_case(self, credential: str) -> dict[str, Any] | None:
        with self._lock, closing(self.connect()) as db:
            row = db.execute(
                "SELECT payload FROM recovery_cases WHERE credential=?", (credential,)
            ).fetchone()
        return json.loads(row[0]) if row else None

    def require_case(self, credential: str) -> dict[str, Any]:
        case = self.get_case(credential)
        if case is None:
            raise KeyError(credential)
        return case

    def save_case(self, case: dict[str, Any]) -> None:
        with self._lock, closing(self.connect()) as db, db:
            db.execute(
                "UPDATE recovery_cases SET payload=? WHERE credential=?",
                (json.dumps(case, ensure_ascii=False), case["credential"]),
            )

    def audit(
        self,
        *,
        method: str,
        path: str,
        end: str | None = None,
        has_body: bool = False,
        body_sha: str | None = None,
        note: str = "",
    ) -> None:
        with self._lock, closing(self.connect()) as db, db:
            db.execute(
                "INSERT INTO recovery_audit (at, method, path, end_key, has_body, body_sha256, note) "
                "VALUES (?,?,?,?,?,?,?)",
                (_now(), method, path, end, 1 if has_body else 0, body_sha, note),
            )

    def audit_list(self, credential: str) -> list[dict[str, Any]]:
        # 审计是全局调用流；按路径中的凭据过滤本单相关记录。
        like = f"%/{credential}%"
        with self._lock, closing(self.connect()) as db:
            rows = db.execute(
                "SELECT at, method, path, end_key, has_body, body_sha256, note "
                "FROM recovery_audit WHERE path LIKE ? ORDER BY id ASC",
                (like,),
            ).fetchall()
        return [
            {
                "at": row[0],
                "method": row[1],
                "path": row[2],
                "end": row[3],
                "has_registration_body": bool(row[4]),
                "body_sha256": row[5],
                "note": row[6],
            }
            for row in rows
        ]

    # ---------- 模拟两端分别上线 / 通知迟到 ----------

    def set_end_online(self, credential: str, end_key: str, online: bool) -> dict[str, Any]:
        case = self.require_case(credential)
        end = case["ends"][end_key]
        end["online"] = bool(online)
        if online and end_key == "new" and end.get("receipt") is None and end["notification_delivered"]:
            self._issue_new_receipt(case)
        self.save_case(case)
        return case

    def deliver_notification(self, credential: str, end_key: str = "new") -> dict[str, Any]:
        case = self.require_case(credential)
        end = case["ends"][end_key]
        end["notification_delivered"] = True
        if end["online"] and end.get("receipt") is None:
            self._issue_new_receipt(case)
        self.save_case(case)
        return case

    @staticmethod
    def _issue_new_receipt(case: dict[str, Any]) -> None:
        case["ends"]["new"]["receipt"] = {
            "receipt_no": "NEW-RCPT-20261208-0002",
            "complete": True,
            "issued_at": _now(),
            "module": case["module"],
            "record_id": None,
            "note": "新版恢复端接手通知到达后出具的完整收据",
        }

    # ---------- 领取 / 核对 / 移交 / 交回凭据 ----------

    def _materialize(self, case: dict[str, Any], end_key: str) -> dict[str, Any]:
        """把收据对应的登记正文幂等落到目标业务模块；正文来自台账而非浏览器。"""
        module = case["module"]
        service = service_for(module)
        if service is None:
            raise ValueError(f"未知业务模块：{module}")
        marker = f"recovery:{case['credential']}"
        existing = next(
            (row for row in service.list_entries(page=1, size=1_000_000)[0]
             if row.get("recovery_credential") == marker),
            None,
        )
        if existing is not None:
            return existing
        entry, missing = service.create_entry(dict(case["registration"]["values"]))
        if missing or entry is None:
            raise ValueError(f"恢复登记缺少必填字段：{'、'.join(missing)}")
        # 打上恢复凭据标记，保证重复领取不会产生第二条记录。
        from app.store import store

        with store.edit(module):
            for row in store.rows(module):
                if row.get("id") == entry["id"]:
                    row["recovery_credential"] = marker
        return entry

    def claim(self, credential: str, end_key: str, *, client_body: dict[str, Any] | None) -> dict[str, Any]:
        case = self.require_case(credential)
        if end_key not in case["ends"]:
            raise KeyError(end_key)
        end = case["ends"][end_key]

        body_values = client_body.get("values") if isinstance(client_body, dict) else None
        sent_body = bool(body_values and any(str(v).strip() for v in body_values.values()))
        if sent_body:
            # 恢复协议不允许浏览器重传登记正文；记录为一次重放尝试，但绝不使用该正文建单。
            case["browser_body_replays"] = int(case.get("browser_body_replays", 0)) + 1

        if not end["online"]:
            return {
                "ok": False,
                "message": f"{end['name']}尚未上线，暂不能从该端领取收据",
                "claimed_ends": self._claimed_ends(case),
                "ready": bool(case.get("ready")),
                "case": self._public_case(case),
            }
        receipt = end.get("receipt")
        if not receipt or not receipt.get("complete"):
            return {
                "ok": False,
                "message": f"{end['name']}尚未出具完整收据（接手通知可能迟到）",
                "claimed_ends": self._claimed_ends(case),
                "ready": bool(case.get("ready")),
                "case": self._public_case(case),
            }

        entry = self._materialize(case, end_key)
        receipt["record_id"] = entry["id"]
        end["claimed"] = True
        end["claimed_at"] = _now()
        case["ready"] = True
        case["restored_entry"] = entry
        case["status"] = "recovered"

        claimed = self._claimed_ends(case)
        if len(claimed) == 2:
            # 两端都领取完成：原来源完成移交，台账进入已核对状态。
            case["handover_done"] = True
            case["status"] = "reconciled"
            case["ends"]["old"]["handed_over"] = True
            case["ends"]["new"]["handed_over"] = True
        self.save_case(case)
        return {
            "ok": True,
            "message": f"已从{end['name']}领取完整收据，恢复「{case['module_name']}」一段办理",
            "claimed_ends": claimed,
            "ready": True,
            "restored_entry_id": entry["id"],
            "case": self._public_case(case),
        }

    def reconcile(self, credential: str, *, client_body: dict[str, Any] | None) -> dict[str, Any]:
        case = self.require_case(credential)
        claimed_before = set(self._claimed_ends(case))
        results: list[dict[str, Any]] = []
        for end_key in ("old", "new"):
            end = case["ends"][end_key]
            if end["claimed"]:
                continue
            if end["online"] and end.get("receipt") and end["receipt"].get("complete"):
                results.append(self.claim(credential, end_key, client_body=client_body))
        case = self.require_case(credential)
        claimed = self._claimed_ends(case)
        newly = [key for key in claimed if key not in claimed_before]
        if not claimed:
            return {
                "ok": False,
                "message": "新旧两端均未具备完整收据，暂无法恢复办理；请等待另一端上线或接手通知",
                "claimed_ends": [],
                "ready": False,
                "case": self._public_case(case),
            }
        return {
            "ok": True,
            "message": (
                "已先恢复可用办理段" if len(claimed) == 1 and len(newly) == 1
                else "两端收据已核对领取，移交与凭据状态可核对"
            ),
            "claimed_ends": claimed,
            "newly_claimed": newly,
            "ready": True,
            "case": self._public_case(case),
        }

    def return_credential(self, credential: str, end_key: str) -> dict[str, Any]:
        case = self.require_case(credential)
        if end_key not in case["ends"]:
            raise KeyError(end_key)
        end = case["ends"][end_key]
        if not end.get("credential_return_required"):
            return {"ok": False, "message": f"{end['name']}无需交回凭据", "case": self._public_case(case)}
        end["credential_returned"] = True
        if end_key == "old":
            case["old_credential_returned"] = True
        self.save_case(case)
        return {"ok": True, "message": f"旧凭据已交回{end['name']}", "case": self._public_case(case)}

    @staticmethod
    def _claimed_ends(case: dict[str, Any]) -> list[str]:
        return [key for key in ("old", "new") if case["ends"][key].get("claimed")]

    def _public_case(self, case: dict[str, Any]) -> dict[str, Any]:
        """对外视图：去掉服务端持有的登记正文，只给字段名与哈希，避免正文经浏览器往返。"""
        public = dict(case)
        public.pop("registration", None)
        public["audit"] = self.audit_list(case["credential"])
        return public


ledger = RecoveryLedger()
