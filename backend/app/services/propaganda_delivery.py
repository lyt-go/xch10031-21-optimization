"""宣传送达领域服务：按村组 + 禁火令版本定位待送任务，守住一条在途单。

现有工作台按「活动主题」做包含匹配，翻到旧批次时会把已撤回的旧令通知、
名称相近的村组一起带出来，还会因为刷新或换人多派一次而生成第二张在途单。
这里把定位键改成「村组（精确）+ 令号/版本」，并用同一事务里的唯一性检查
保证同一村组同一版本只有一张在途送达单。旧令纸件的交回与补报单独留痕，
不和新版的有效签收合并。
"""
from __future__ import annotations

from datetime import date, datetime
import re
from typing import Any

from app.services.base import BaseModuleService
from app.store import store

# 送达单状态
STATUS_TODO = "待派单"      # 还没有能到现场的指派
STATUS_ASSIGNED = "已派单"  # 已有执行人，纸件尚未领走
STATUS_TRANSIT = "在途"     # 纸件已领、尚未签收
STATUS_DONE = "已送达"      # 有效签收，计入该令号
STATUS_WITHDRAWN = "已撤回" # 旧令撤回通知，不参与待送
STATUS_RETURNED = "已交回"  # 旧纸件已交回
STATUS_REPORTED = "已补报"  # 旧纸件实际送达情况已补报（不计入新令）

PENDING_STATUSES = (STATUS_TODO, STATUS_ASSIGNED, STATUS_TRANSIT)
HISTORY_STATUSES = (STATUS_DONE, STATUS_WITHDRAWN, STATUS_RETURNED, STATUS_REPORTED)
ACTIVE_BAN_STATUSES = ("已签发", "已发布", "已延期")
PAPER_HELD = "在外勤"
PAPER_NONE = "未领件"


def _text(value: Any) -> str:
    return str(value or "").strip()


def _day(value: Any) -> date | None:
    match = re.search(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", _text(value))
    if not match:
        return None
    try:
        return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:
        return None


def _village_list(value: Any) -> list[str]:
    return [
        part.strip()
        for part in re.split(r"[、,，;；/]+", _text(value))
        if part.strip()
    ]


class PropagandaDeliveryService(BaseModuleService):
    MODULE = "propaganda_delivery"
    ENTITY = "送达单"
    OPERATION_TERM = "续派送达"
    ACTION_HOLD = None
    # 上一次续派是否只是重复核对（交给路由回执，不落库）。
    last_duplicate = False
    # 通用登记遇到重复在途单时的提示；由路由转成失败回执。
    last_conflict = ""
    LIST_FIELDS = [
        "村组", "令号", "版本", "任务编号", "执行人",
        "派单时间", "领件时间", "签收日期", "原件状态", "原件回收人", "备注说明",
    ]
    REQUIRED_FIELDS = ["村组", "令号", "执行人"]
    STATUS_ORDER = [
        STATUS_TODO, STATUS_ASSIGNED, STATUS_TRANSIT,
        STATUS_DONE, STATUS_RETURNED, STATUS_REPORTED, STATUS_WITHDRAWN,
    ]
    ACTION_RULES = {
        "续派送达": STATUS_ASSIGNED,
        "领取纸件": STATUS_TRANSIT,
        "签收送达": STATUS_DONE,
        "交回原件": STATUS_RETURNED,
        "报告实际送达": STATUS_REPORTED,
        "撤回通知": STATUS_WITHDRAWN,
    }
    NEGATIVE_ACTIONS = ["撤回通知"]

    # ---- 查询 ---------------------------------------------------------
    def _bans(self) -> list[dict[str, Any]]:
        return list(store.rows("fireban_issue"))

    def ban_entry(self, ban_no: str) -> dict[str, Any] | None:
        return next((row for row in self._bans() if _text(row.get("令号")) == _text(ban_no)), None)

    def ban_version(self, ban: dict[str, Any] | None) -> str:
        if not ban:
            return ""
        return _text(ban.get("版本")) or _text(ban.get("令号"))

    def ban_coverage(self, ban: dict[str, Any] | None) -> list[str]:
        if not ban:
            return []
        return _village_list(ban.get("覆盖村组")) or _village_list(ban.get("发布区域"))

    def ban_is_active(
        self, ban_no: str, village: str | None = None, on: date | None = None,
    ) -> tuple[bool, str]:
        """该轮是否仍有权传达：状态、覆盖村组和生效区间三项都要过。"""
        ban = self.ban_entry(ban_no)
        if ban is None:
            return False, f"令号 {ban_no or '（空）'} 不存在，无法核验"
        status = _text(ban.get("status"))
        if ban.get("已撤回") or status not in ACTIVE_BAN_STATUSES:
            return False, f"令号 {ban_no} 当前状态为「{status or '未知'}」，已无权传达"
        if village and _text(village) not in self.ban_coverage(ban):
            return False, f"令号 {ban_no} 的生效范围未覆盖村组「{village}」"
        today = on or date.today()
        start = _day(ban.get("生效时间"))
        end = _day(ban.get("截止时间"))
        if start and today < start:
            return False, f"令号 {ban_no} 尚未生效（{_text(ban.get('生效时间'))}）"
        if end and today > end:
            return False, f"令号 {ban_no} 已过截止时间（{_text(ban.get('截止时间'))}）"
        return True, ""

    def active_ban_for(self, village: str, on: date | None = None) -> dict[str, Any] | None:
        candidates = []
        for ban in self._bans():
            ok, _ = self.ban_is_active(_text(ban.get("令号")), village, on)
            if ok:
                candidates.append(ban)
        if not candidates:
            return None
        return max(candidates, key=lambda row: _day(row.get("生效时间")) or date.min)

    @staticmethod
    def _match(field: str, expected: str, row: dict[str, Any]) -> bool:
        value = _text(row.get(field))
        if field in ("村组", "令号", "版本", "执行人", "签收日期", "任务编号"):
            return value == _text(expected)
        return _text(expected).casefold() in value.casefold()

    def list_entries(
        self,
        *,
        filters: dict[str, str] | None = None,
        keyword: str | None = None,
        status: str | None = None,
        page: int = 1,
        size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        rows = list(store.rows(self.MODULE))
        for field, expected in (filters or {}).items():
            if field in self.LIST_FIELDS and _text(expected):
                rows = [row for row in rows if self._match(field, expected, row)]
        if keyword:
            needle = _text(keyword).casefold()
            rows = [
                row for row in rows
                if any(needle in _text(row.get(field)).casefold() for field in self.LIST_FIELDS)
            ]
        if status:
            wanted = {_text(item) for item in status.split(",") if _text(item)}
            rows = [row for row in rows if _text(row.get("status")) in wanted]
        else:
            # 旧令撤回通知不混进待送结果。
            rows = [row for row in rows if _text(row.get("status")) != STATUS_WITHDRAWN]
        rows.sort(key=lambda row: int(row.get("id", 0)))
        total = len(rows)
        start = (page - 1) * size
        return rows[start:start + size], total

    def pending(
        self, *, village: str | None = None, ban_no: str | None = None,
        version: str | None = None, executor: str | None = None,
    ) -> list[dict[str, Any]]:
        """待送任务：村组精确匹配，同村组同版本只保留一张在途单。

        旧令已撤回的记录、已交回/已补报/已送达的记录都不算待送。
        旧版本任务如果不是当前有效令号，会带上 can_dispatch=False 和原因，
        值守席据此先处理旧纸件，而不是再派一次。
        """
        rows = list(store.rows(self.MODULE))
        if village:
            rows = [row for row in rows if _text(row.get("村组")) == _text(village)]
        if ban_no:
            rows = [row for row in rows if _text(row.get("令号")) == _text(ban_no)]
        if version:
            rows = [row for row in rows if _text(row.get("版本")) == _text(version)]
        if executor:
            rows = [row for row in rows if _text(row.get("执行人")) == _text(executor)]
        rows = [row for row in rows if _text(row.get("status")) in PENDING_STATUSES]

        chosen: dict[tuple[str, str], dict[str, Any]] = {}
        for row in rows:
            key = (_text(row.get("村组")), _text(row.get("版本")))
            current = chosen.get(key)
            if current is None:
                chosen[key] = row
                continue
            # 已有纸件在外勤手里的那条优先保留，其余作为历史重复单不展示。
            if (
                _text(row.get("原件状态")) == PAPER_HELD
                and _text(current.get("原件状态")) != PAPER_HELD
            ) or (
                _text(row.get("status")) == STATUS_TRANSIT
                and _text(current.get("status")) != STATUS_TRANSIT
            ):
                row["_duplicate_of"] = current.get("id")
                chosen[key] = row
            else:
                row["_duplicate_of"] = chosen[key].get("id")

        result = []
        for row in chosen.values():
            ok, reason = self.ban_is_active(_text(row.get("令号")), _text(row.get("村组")))
            annotated = {
                **row,
                "令号有效": ok,
                "可派单": ok,
                "不可派单原因": reason,
                "原件在外勤": _text(row.get("原件状态")) == PAPER_HELD,
            }
            result.append(annotated)
        result.sort(key=lambda row: int(row.get("id", 0)))
        return result

    def old_paper_tasks(self) -> list[dict[str, Any]]:
        """还在外勤手里的原纸件：谁持有、谁负责收回、旧令是否已撤回。"""
        rows = list(store.rows(self.MODULE))
        result = []
        for row in rows:
            if _text(row.get("原件状态")) not in (PAPER_HELD, PAPER_NONE):
                continue
            if _text(row.get("status")) not in (STATUS_ASSIGNED, STATUS_TRANSIT):
                continue
            ok, reason = self.ban_is_active(_text(row.get("令号")), _text(row.get("村组")))
            result.append({
                **row,
                "旧令仍有效": ok,
                "处理原因": reason or "当前令号仍有效，可继续送达",
                "待处理": (
                    "交回原件或报告实际送达"
                    if _text(row.get("原件状态")) == PAPER_HELD and not ok
                    else "领取纸件或改派"
                    if not ok or _text(row.get("原件状态")) == PAPER_NONE
                    else "继续送达"
                ),
            })
        return result

    def trace(
        self, *, ban_no: str | None = None, executor: str | None = None,
        signed_date: str | None = None,
    ) -> list[dict[str, Any]]:
        """按原令号、执行人、签收日期追查已认领的送达结果。"""
        rows = list(store.rows(self.MODULE))
        if ban_no:
            rows = [row for row in rows if _text(row.get("令号")) == _text(ban_no)]
        if executor:
            rows = [row for row in rows if _text(row.get("执行人")) == _text(executor)]
        if signed_date:
            rows = [row for row in rows if _text(row.get("签收日期")) == _text(signed_date)]
        rows = [row for row in rows if _text(row.get("status")) in
                (STATUS_DONE, STATUS_REPORTED, STATUS_RETURNED)]
        rows.sort(key=lambda row: int(row.get("id", 0)))
        return rows

    def candidates(self, village: str, version: str) -> list[dict[str, Any]]:
        """新版传达可接手的执行人：排除已在该版本在途的人，标出旧纸件状态。"""
        result = []
        seen: set[str] = set()
        tasks = list(store.rows(self.MODULE))
        eligible = self.ban_version(self.active_ban_for(village))
        for row in tasks:
            person = _text(row.get("执行人"))
            if not person or person in seen:
                continue
            seen.add(person)
            same_version = any(
                _text(item.get("执行人")) == person
                and _text(item.get("村组")) == _text(village)
                and _text(item.get("版本")) == _text(version)
                and _text(item.get("status")) in PENDING_STATUSES
                for item in tasks
            )
            holds_old = any(
                _text(item.get("执行人")) == person
                and _text(item.get("村组")) == _text(village)
                and _text(item.get("版本")) != _text(version)
                and _text(item.get("原件状态")) == PAPER_HELD
                and _text(item.get("status")) in PENDING_STATUSES
                for item in tasks
            )
            can_take = bool(eligible and eligible == _text(version) and not same_version)
            result.append({
                "执行人": person,
                "可接手": can_take,
                "已在该版本在途": same_version,
                "手上有旧纸件": holds_old,
                "接手前需处理": "先交回旧件或报告实际送达" if holds_old else "",
                "不可接手原因": (
                    ""
                    if can_take
                    else f"版本「{version}」不是该村组当前仍有权传达的令号"
                    if not eligible or eligible != _text(version)
                    else "该执行人在此版本已有在途单"
                ),
            })
        return result

    # ---- 写入 ---------------------------------------------------------
    @staticmethod
    def _next_id(rows: list[dict[str, Any]]) -> int:
        return max((int(row.get("id", 0)) for row in rows), default=0) + 1

    @staticmethod
    def _next_task_no(rows: list[dict[str, Any]]) -> str:
        return f"PD-{date.today():%Y}-{len(rows) + 1:04d}"

    @staticmethod
    def _active_pair(rows: list[dict[str, Any]], village: str, version: str) -> dict[str, Any] | None:
        return next(
            (
                row for row in rows
                if _text(row.get("村组")) == _text(village)
                and _text(row.get("版本")) == _text(version)
                and _text(row.get("status")) in PENDING_STATUSES
            ),
            None,
        )

    def _append_contact(self, row: dict[str, Any], kind: str, person: str, when: str, note: str = "") -> None:
        row.setdefault("联系记录", []).append({
            "类型": kind, "执行人": person, "时间": when, "说明": note,
        })

    def reissue(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, str, bool]:
        """重新签发续派送达单：先核对令号，再保证同村组同版本只有一张在途单。"""
        village = _text(values.get("村组") or values.get("village"))
        executor = _text(values.get("执行人") or values.get("executor"))
        ban_no = _text(values.get("令号") or values.get("ban_no"))
        version = _text(values.get("版本") or values.get("version"))
        old_handling = _text(values.get("旧件处理") or values.get("old_handling"))
        signed_date = _text(values.get("签收日期") or values.get("signed_date"))
        receiver = _text(values.get("原件回收人") or values.get("receiver"))

        if not village:
            return None, "缺少村组，无法定位待送任务", False
        if not executor:
            return None, "缺少执行人：新版本首次传达必须有一条能到现场的指派", False

        with store.edit_many([self.MODULE, "fireban_issue"]):
            # 就地编辑事务快照里的列表，写入才能落库（不能复制）。
            tasks = store.rows(self.MODULE)
            if not ban_no:
                current = self.active_ban_for(village)
                ban_no = _text(current.get("令号")) if current else ""
            if not ban_no:
                return None, f"村组「{village}」没有仍有权传达的禁火令，无法续派", False
            ok, reason = self.ban_is_active(ban_no, village)
            if not ok:
                return None, f"续派核对未通过：{reason}", False
            ban = self.ban_entry(ban_no) or {}
            version = version or self.ban_version(ban)

            existing = self._active_pair(tasks, village, version)
            if existing is not None:
                self._append_contact(existing, "重复续派核对", executor,
                                     datetime.now().isoformat(timespec="seconds"),
                                     "已有在途送达单，未生成第二张")
                return existing, (
                    f"村组「{village}」+ 版本「{version}」已有在途送达单"
                    f"（{_text(existing.get('任务编号'))}，执行人 {_text(existing.get('执行人'))}），"
                    "本次只做核对，不重复签发。"
                ), True

            # 同一村组旧版本还在外勤手里的纸件，必须先交回或补报。
            old_task = next(
                (
                    row for row in tasks
                    if _text(row.get("村组")) == _text(village)
                    and _text(row.get("版本")) != _text(version)
                    and _text(row.get("执行人")) == executor
                    and _text(row.get("原件状态")) == PAPER_HELD
                    and _text(row.get("status")) in PENDING_STATUSES
                ),
                None,
            )
            if old_task is not None:
                if not old_handling:
                    return None, (
                        f"执行人 {executor} 手上还有旧令 {_text(old_task.get('令号'))}"
                        f"的纸件（{_text(old_task.get('任务编号'))}），请先交回原件或报告实际送达，"
                        "再提交续派。"
                    ), False
                if old_handling in ("交回", "交回原件"):
                    if not receiver:
                        return None, "交回旧件需指定原件回收人，明确谁负责收回在外勤手里的原纸件", False
                    old_task.update({
                        "status": STATUS_RETURNED,
                        "pending": False,
                        "原件状态": "已交回",
                        "原件回收人": receiver,
                    })
                    self._append_contact(old_task, "交回原件", executor,
                                         datetime.now().isoformat(timespec="seconds"),
                                         f"由 {receiver} 收回")
                elif old_handling in ("补报", "报告实际送达", "报告"):
                    if not signed_date:
                        return None, "报告实际送达需填写签收日期", False
                    old_task.update({
                        "status": STATUS_REPORTED,
                        "pending": False,
                        "原件状态": "已补报",
                        "签收日期": signed_date,
                        "有效送达": False,
                        "备注说明": "旧令纸件补报，不计入新令有效送达",
                    })
                    self._append_contact(old_task, "报告实际送达", executor,
                                         datetime.now().isoformat(timespec="seconds"),
                                         f"签收日期 {signed_date}")
                else:
                    return None, "旧件处理只能选择「交回」或「补报」", False

            entry = {
                "id": self._next_id(tasks),
                "status": STATUS_ASSIGNED,
                "pending": True,
                "abnormal": False,
                "任务编号": self._next_task_no(tasks),
                "令号": ban_no,
                "版本": version,
                "村组": village,
                "执行人": executor,
                "派单时间": datetime.now().isoformat(timespec="seconds"),
                "领件时间": "",
                "签收日期": "",
                "原件状态": PAPER_NONE,
                "原件回收人": "",
                "有效送达": False,
                "联系记录": [],
                "备注说明": _text(values.get("备注说明")) or "续派送达单",
            }
            self._append_contact(entry, "续派", executor,
                                 entry["派单时间"], f"令号 {ban_no} / 版本 {version}")
            tasks.append(entry)
            return entry, f"已签发续派送达单 {entry['任务编号']}，指派 {executor} 到 {village}", False

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        """通用登记入口同样守住唯一性，避免多个人重派生成第二张在途单。"""
        village = _text(values.get("村组"))
        executor = _text(values.get("执行人"))
        ban_no = _text(values.get("令号"))
        version = _text(values.get("版本")) or self.ban_version(self.ban_entry(ban_no))
        missing = [field for field in self.REQUIRED_FIELDS if not _text(values.get(field))]
        if not version:
            missing.append("版本")
        if missing:
            return None, missing
        with store.edit(self.MODULE):
            rows = store.rows(self.MODULE)
            existing = self._active_pair(rows, village, version)
            if existing is not None:
                # 不能悄悄生成第二张在途单，直接把已有单号回给调用方核对。
                self.last_conflict = (
                    f"村组「{village}」+ 版本「{version}」已有在途送达单"
                    f"（{existing.get('任务编号')}，执行人 {existing.get('执行人')}），"
                    "请核对现有送达单，不重复签发"
                )
                return None, []
            entry = {
                "id": self._next_id(rows),
                "status": STATUS_ASSIGNED,
                "pending": True,
                "abnormal": False,
                "任务编号": self._next_task_no(rows),
                "令号": ban_no,
                "版本": version,
                "村组": village,
                "执行人": executor,
                "派单时间": datetime.now().isoformat(timespec="seconds"),
                "领件时间": "",
                "签收日期": "",
                "原件状态": PAPER_NONE,
                "原件回收人": "",
                "有效送达": False,
                "联系记录": [],
                "备注说明": _text(values.get("备注说明")),
            }
            rows.append(entry)
            return entry, []

    def run_action(
        self, entry_id: int, action: str, *,
        values: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        # 续派可以只带村组/执行人，不指向已有记录，因此单独开跨模块事务。
        if action == "续派送达":
            entry, message, duplicate = self.reissue(values or {})
            self.last_duplicate = duplicate
            return entry, message
        with store.edit(self.MODULE):
            return self._run_action(entry_id, action, values or {})

    def _run_action(self, entry_id: int, action: str, values: dict[str, Any] | None = None) -> tuple[dict[str, Any] | None, str]:
        values = values or {}
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"送达单 {entry_id} 不存在或已归档"
        status = _text(entry.get("status"))
        now = datetime.now().isoformat(timespec="seconds")
        signed_date = _text(values.get("签收日期") or values.get("signed_date"))
        receiver = _text(values.get("原件回收人") or values.get("receiver"))
        person = _text(values.get("执行人") or values.get("executor")) or _text(entry.get("执行人"))

        if action in ("领取纸件", "领件"):
            if status not in (STATUS_ASSIGNED, STATUS_TODO):
                return None, f"当前状态「{status}」不能领取纸件"
            ok, reason = self.ban_is_active(_text(entry.get("令号")), _text(entry.get("村组")))
            if not ok:
                return None, f"领件核对未通过：{reason}"
            entry.update({
                "status": STATUS_TRANSIT, "pending": True,
                "领件时间": now, "原件状态": PAPER_HELD,
            })
            self._append_contact(entry, "领取纸件", person, now)
            return entry, f"已领取纸件，{_text(entry.get('任务编号'))} 进入在途"
        if action in ("签收送达", "签收"):
            if status != STATUS_TRANSIT:
                return None, f"当前状态「{status}」不能签收；同一份送达单只能产生一次有效签收"
            if not signed_date:
                return None, "签收送达需填写签收日期"
            ok, reason = self.ban_is_active(_text(entry.get("令号")), _text(entry.get("村组")))
            if not ok:
                return None, f"签收核对未通过：{reason}"
            entry.update({
                "status": STATUS_DONE, "pending": False,
                "签收日期": signed_date, "有效送达": True,
                "原件状态": "已签收",
            })
            self._append_contact(entry, "有效签收", person, now, f"签收日期 {signed_date}")
            return entry, f"{_text(entry.get('任务编号'))} 已送达并记入令号 {_text(entry.get('令号'))}"
        if action in ("交回原件", "交回旧件"):
            if _text(entry.get("原件状态")) != PAPER_HELD:
                return None, "该送达单没有在外勤手里的原纸件，无需交回"
            if not receiver:
                return None, "需指定原件回收人，明确谁负责收回原纸件"
            entry.update({
                "status": STATUS_RETURNED, "pending": False,
                "原件状态": "已交回", "原件回收人": receiver,
            })
            self._append_contact(entry, "交回原件", person, now, f"由 {receiver} 收回")
            return entry, f"原件已交回，回收责任人 {receiver}"
        if action in ("报告实际送达", "补报"):
            if _text(entry.get("原件状态")) != PAPER_HELD:
                return None, "该送达单没有可补报的旧纸件"
            if not signed_date:
                return None, "报告实际送达需填写签收日期"
            entry.update({
                "status": STATUS_REPORTED, "pending": False,
                "原件状态": "已补报", "签收日期": signed_date,
                "有效送达": False,
                "备注说明": "旧令纸件补报，不计入新令有效送达",
            })
            self._append_contact(entry, "报告实际送达", person, now, f"签收日期 {signed_date}")
            return entry, "旧纸件实际送达已补报（仅留痕，不计入新令有效送达）"
        if action in ("改派", "指派"):
            if status not in (STATUS_TODO, STATUS_ASSIGNED):
                return None, f"当前状态「{status}」不能改派"
            if not person:
                return None, "缺执行人，无法改派"
            entry.update({"执行人": person, "status": STATUS_ASSIGNED, "pending": True})
            self._append_contact(entry, "改派", person, now)
            return entry, f"{_text(entry.get('任务编号'))} 已改派给 {person}"
        if action == "撤回通知":
            entry.update({"status": STATUS_WITHDRAWN, "pending": False, "abnormal": False})
            return entry, "已标记为旧令撤回通知，不再进入待送结果"
        return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
