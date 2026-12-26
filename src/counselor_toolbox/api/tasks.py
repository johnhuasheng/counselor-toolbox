"""截止日期看板接口。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel

from .common import get_ctx

router = APIRouter(prefix="/api/tasks")


def _thresholds(request: Request) -> dict[str, Any]:
    value = get_ctx(request).settings.get("urgency") or {}
    return dict(value)


@router.get("")
def list_tasks(request: Request) -> dict[str, Any]:
    ctx = get_ctx(request)
    thresholds = _thresholds(request)
    tasks = ctx.tasks.list(thresholds)
    return {"tasks": [t.to_dict() for t in tasks], "summary": ctx.tasks.summary(thresholds), "thresholds": thresholds}


class TaskBody(BaseModel):
    title: str
    due_at: str
    description: str = ""


@router.post("")
def create_task(request: Request, body: TaskBody) -> dict[str, int]:
    return {"id": get_ctx(request).tasks.create(body.title, body.due_at, body.description)}


@router.put("/{task_id}")
def update_task(request: Request, task_id: int, body: TaskBody) -> dict[str, bool]:
    get_ctx(request).tasks.update(task_id, body.title, body.due_at, body.description)
    return {"ok": True}


class DoneBody(BaseModel):
    done: bool = True


@router.post("/{task_id}/done")
def set_done(request: Request, task_id: int, body: DoneBody) -> dict[str, bool]:
    get_ctx(request).tasks.set_done(task_id, body.done)
    return {"ok": True}


@router.delete("/{task_id}")
def delete_task(request: Request, task_id: int) -> dict[str, bool]:
    get_ctx(request).tasks.delete(task_id)
    return {"ok": True}
