"""宣传统一送达查询：待送任务、旧纸件回收、签收追溯与换发范围。"""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException, Query

from app.services import service_for

router = APIRouter(prefix="/api/propaganda-delivery", tags=["宣传送达"])


def _delivery():
    service = service_for("propaganda_delivery")
    assert service is not None
    return service


@router.get("/pending")
def pending_tasks(
    village: str | None = Query(default=None),
    ban_no: str | None = Query(default=None, alias="令号"),
    version: str | None = Query(default=None),
    executor: str | None = Query(default=None),
) -> dict:
    """按村组 + 令号版本定位待送任务；旧令撤回通知、相近名称村组不会混入。"""
    items = _delivery().pending(
        village=village, ban_no=ban_no, version=version, executor=executor)
    return {"items": items, "total": len(items)}


@router.get("/old-paper")
def old_paper() -> dict:
    """还在外勤手里的原纸件：持有执行人、回收责任人、旧令是否已撤回。"""
    items = _delivery().old_paper_tasks()
    return {"items": items, "total": len(items)}


@router.get("/trace")
def trace(
    ban_no: str | None = Query(default=None, alias="令号"),
    executor: str | None = Query(default=None, alias="执行人"),
    signed_date: str | None = Query(default=None, alias="签收日期"),
) -> dict:
    """按原令号、执行人和签收日期追查已认领的送达结果。"""
    items = _delivery().trace(ban_no=ban_no, executor=executor, signed_date=signed_date)
    return {"items": items, "total": len(items)}


@router.get("/candidates")
def candidates(
    village: str = Query(...),
    version: str | None = Query(default=None),
) -> dict:
    """新版传达的可接手执行人，标出谁手上还压着旧纸件。"""
    delivery = _delivery()
    if not version:
        ban = delivery.active_ban_for(village, date.today())
        version = delivery.ban_version(ban)
    items = delivery.candidates(village, version)
    return {"version": version, "items": items, "total": len(items)}


@router.post("/reissue")
def reissue(values: dict) -> dict:
    """续派送达单：核对令号有效性与同村组同版本唯一性后再签发。"""
    delivery = _delivery()
    entry, message, duplicate = delivery.reissue(values)
    return {
        "ok": entry is not None,
        "message": message,
        "entry": entry,
        "duplicate": duplicate,
    }


@router.get("/scope/{ban_no}")
def scope(ban_no: str) -> dict:
    """换发后向宣传行动交付的生效范围。"""
    service = service_for("fireban_issue")
    assert service is not None
    result = service.scope(ban_no)
    if not result:
        raise HTTPException(status_code=404, detail=f"令号 {ban_no} 不存在")
    return result
