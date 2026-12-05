"""禁火令发布领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。

换发是新旧交替的正式动作：旧令随即失去传达权（状态转「已解除」），新令带
独立的令号、版本、覆盖村组与生效/截止日期。宣传行动只读取这里交付的生效范围。
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

from app.services.base import BaseModuleService
from app.store import store


def _text(value: Any) -> str:
    return str(value or "").strip()


class FirebanIssueService(BaseModuleService):
    MODULE = "fireban_issue"
    ENTITY = "禁火令"
    OPERATION_TERM = "草拟文稿"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "令号", "版本", "发布区域", "覆盖村组", "禁止行为",
        "生效时间", "截止时间", "发布机关", "签发人", "备注说明",
    ]
    REQUIRED_FIELDS = ["令号", "发布区域", "禁止行为"]
    STATUS_ORDER = ["草拟中", "已签发", "已发布", "已解除", "已延期"]
    ACTION_RULES = {"草拟文稿": "已签发", "签发下令": "已发布", "发布执行": "已解除", "解除命令": "已延期"}
    NEGATIVE_ACTIONS = []

    def _run_action(
        self, entry_id: int, action: str, values: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        if action not in ("换发", "换发新版本"):
            return super()._run_action(entry_id, action, values)
        values = values or {}
        old = store.find(self.MODULE, entry_id)
        if old is None:
            return None, f"禁火令 {entry_id} 不存在或已归档"
        ban_no = _text(values.get("令号"))
        version = _text(values.get("版本")) or _text(values.get("生效时间"))
        start = _text(values.get("生效时间"))
        end = _text(values.get("截止时间"))
        if not ban_no:
            return None, "换发需给出新令号"
        if not start or not end:
            return None, "换发需给出新的生效时间和截止时间"
        rows = store.rows(self.MODULE)
        if any(_text(row.get("令号")) == ban_no for row in rows if int(row.get("id", 0)) != int(old.get("id", 0))):
            return None, f"令号 {ban_no} 已被占用，换发必须使用新令号"
        coverage = values.get("覆盖村组") or old.get("覆盖村组")
        if not coverage:
            return None, "换发需明确覆盖村组，供宣传行动筛待送任务"
        new_entry = {
            "id": max((int(row.get("id", 0)) for row in rows), default=0) + 1,
            "status": "已签发",
            "pending": True,
            "abnormal": False,
            "令号": ban_no,
            "版本": version,
            "发布区域": _text(values.get("发布区域")) or old.get("发布区域"),
            "覆盖村组": coverage,
            "禁止行为": _text(values.get("禁止行为")) or old.get("禁止行为"),
            "生效时间": start,
            "截止时间": end,
            "发布机关": _text(values.get("发布机关")) or old.get("发布机关"),
            "签发人": _text(values.get("签发人")) or old.get("签发人"),
            "换发自": _text(old.get("令号")),
            "换发时间": datetime.now().isoformat(timespec="seconds"),
            "备注说明": _text(values.get("备注说明")) or f"由 {_text(old.get('令号'))} 换发",
        }
        old.update({
            "status": "已解除",
            "pending": False,
            "备注说明": f"已由 {ban_no} 换发",
        })
        rows.append(new_entry)
        return new_entry, f"已换发 {ban_no}（{version}），生效范围覆盖：{coverage}"

    def scope(self, ban_no: str) -> dict[str, Any] | None:
        """向宣传行动交付的生效范围：覆盖村组、版本与生效截止日期。"""
        ban = next((row for row in store.rows(self.MODULE) if _text(row.get("令号")) == _text(ban_no)), None)
        if ban is None:
            return None
        status = _text(ban.get("status"))
        return {
            "令号": _text(ban.get("令号")),
            "版本": _text(ban.get("版本")) or _text(ban.get("令号")),
            "发布区域": _text(ban.get("发布区域")),
            "覆盖村组": [part.strip() for part in
                        _text(ban.get("覆盖村组")).replace("，", "、").replace(",", "、").split("、")
                        if part.strip()],
            "生效时间": _text(ban.get("生效时间")),
            "截止时间": _text(ban.get("截止时间")),
            "status": status,
            "仍可传达": status in ("已签发", "已发布", "已延期") and not ban.get("已撤回"),
        }
