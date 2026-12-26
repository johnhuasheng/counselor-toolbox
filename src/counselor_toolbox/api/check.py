"""提交核对与催交接口。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, File, Form, Request, UploadFile
from pydantic import BaseModel

from .. import i18n
from ..context import AppContext
from ..core.submission import CheckResult, build_reminder, check_submissions
from ..core.table_io import SheetSpec, Table, write_xlsx
from ..errors import UserError
from .common import get_ctx, output_payload, read_upload_sheets

router = APIRouter(prefix="/api/check")


def reminder_text(ctx: AppContext, missing: list[dict[str, str]], style: str, task: str, deadline: str) -> str:
    template = str(ctx.settings.get("reminder_template") or "") or i18n.t("reminder.default_template")
    if not missing:
        return i18n.t("reminder.all_submitted", task=task)
    return build_reminder(missing, template, style, task, deadline, i18n.t("reminder.deadline_part"))


@router.post("/run")
async def run(
    request: Request,
    files: list[UploadFile] | None = File(None),
    merged_id: str = Form(""),
    grade: str = Form(""),
    class_name: str = Form(""),
    task: str = Form(""),
    deadline: str = Form(""),
    style: str = Form(""),
) -> dict[str, Any]:
    ctx = get_ctx(request)
    roster = ctx.roster.lite(grade, class_name)
    if not roster:
        raise UserError("errors.check_roster_empty" if ctx.roster.count() == 0 else "errors.check_scope_empty")
    tables: list[Table] = []
    if merged_id:
        tables.append(ctx.jobs.get(merged_id))
    for f in files or []:
        tables.extend(await read_upload_sheets(ctx, f))
    if not tables:
        raise UserError("errors.check_need_files")
    result = check_submissions(roster, tables, ctx.aliases())
    style = style or str(ctx.settings.get("reminder_style", "by_class"))
    check_id = ctx.jobs.put({"result": result, "task": task, "deadline": deadline})
    data = result.to_dict()
    data.update(check_id=check_id, style=style, reminder=reminder_text(ctx, result.missing, style, task, deadline))
    return data


class ReminderBody(BaseModel):
    check_id: str
    style: str = "by_class"
    task: str = ""
    deadline: str = ""


@router.post("/reminder")
def reminder(request: Request, body: ReminderBody) -> dict[str, str]:
    ctx = get_ctx(request)
    job = ctx.jobs.get(body.check_id)
    result: CheckResult = job["result"]
    return {"reminder": reminder_text(ctx, result.missing, body.style, body.task, body.deadline)}


class ExportBody(BaseModel):
    check_id: str


@router.post("/export")
def export(request: Request, body: ExportBody) -> dict[str, Any]:
    ctx = get_ctx(request)
    result: CheckResult = ctx.jobs.get(body.check_id)["result"]
    labels = ctx.field_labels()
    headers = [labels["student_id"], labels["name"], labels["grade"], labels["class_name"]]

    def rows(items: list[dict[str, str]]) -> list[list[str]]:
        return [[s["student_id"], s["name"], s.get("grade", ""), s.get("class_name", "")] for s in items]

    folder = ctx.new_output_dir("feature.check")
    path = folder / f"{i18n.t('check.output_file')}.xlsx"
    text_cols = {labels["student_id"]}
    sheets = [
        SheetSpec(i18n.t("check.sheet_missing"), headers, rows(result.missing), text_cols),
        SheetSpec(i18n.t("check.sheet_submitted"), headers, rows(result.submitted), text_cols),
    ]
    if result.unknown:
        sheets.append(
            SheetSpec(
                i18n.t("check.sheet_unknown"),
                [labels["student_id"], labels["name"], i18n.t("check.col_source"), i18n.t("check.col_hint")],
                [[u["student_id"], u["name"], u["source"], u.get("hint_student_id", "")] for u in result.unknown],
                text_cols,
            )
        )
    write_xlsx(path, sheets)
    return output_payload(ctx, path, folder)
