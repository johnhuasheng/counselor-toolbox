"""多表格合并接口：分析（给出列映射建议）→ 用户确认 → 执行合并。"""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, File, Form, Request, UploadFile
from pydantic import BaseModel

from .. import i18n
from ..core.merge import MergeResult, merge_tables, propose_mapping
from ..core.roster import TEXT_FIELDS
from ..core.table_io import SheetSpec, Table, write_xlsx
from ..errors import UserError
from .common import get_ctx, output_payload, preview_rows, read_upload_sheets

router = APIRouter(prefix="/api/merge")
MAX_FILES = 200


@router.post("/analyze")
async def analyze(
    request: Request, files: list[UploadFile] = File(...), mtimes: str = Form("[]")
) -> dict[str, Any]:
    ctx = get_ctx(request)
    if len(files) < 1:
        raise UserError("errors.merge_need_files")
    if len(files) > MAX_FILES:
        raise UserError("errors.too_many_files", max=MAX_FILES)
    per_file = [await read_upload_sheets(ctx, f) for f in files]
    tables = [t for group in per_file for t in group]
    if len(tables) > MAX_FILES:
        raise UserError("errors.too_many_files", max=MAX_FILES)
    try:
        file_times = [float(x) for x in json.loads(mtimes)]
    except (ValueError, TypeError):
        file_times = []
    if len(file_times) != len(per_file):
        file_times = [float(i) for i in range(len(per_file))]
    # 同一文件的各工作表沿用该文件的修改时间
    times = [file_times[i] for i, group in enumerate(per_file) for _ in group]
    # 按文件修改时间从旧到新（相同则按上传顺序）
    order = sorted(range(len(tables)), key=lambda i: (times[i], i))
    proposal = propose_mapping(tables, ctx.aliases())
    job_id = ctx.jobs.put({"tables": tables, "order": order})
    return {
        "job_id": job_id,
        "files": [
            {
                "name": t.source_name,
                "sheet": t.sheet_name,
                "header_row": t.header_row,
                "headers": t.headers,
                "row_count": len(t.rows),
                "preview": preview_rows(t, 3),
            }
            for t in tables
        ],
        "proposal": proposal.to_dict(),
    }


class ExecuteBody(BaseModel):
    job_id: str
    mappings: list[dict[str, str | None]]
    dedupe_key: str | None = None
    time_column: str | None = None


def _text_columns(ctx: Any, headers: list[str]) -> set[str]:
    book = ctx.aliases()
    return {h for h in headers if book.group_of(h) in TEXT_FIELDS}


@router.post("/execute")
def execute(request: Request, body: ExecuteBody) -> dict[str, Any]:
    ctx = get_ctx(request)
    job = ctx.jobs.get(body.job_id)
    tables: list[Table] = job["tables"]
    if len(body.mappings) != len(tables):
        raise UserError("errors.bad_request")
    result: MergeResult = merge_tables(
        tables,
        body.mappings,
        file_order=job["order"],
        dedupe_key=body.dedupe_key or None,
        time_column=body.time_column or None,
        source_column=i18n.t("merge.source_column"),
    )
    if not result.rows:
        raise UserError("errors.merge_empty_result")
    folder = ctx.new_output_dir("feature.merge")
    path = folder / f"{i18n.t('merge.output_file')}.xlsx"
    sheets = [SheetSpec(i18n.t("merge.sheet_merged"), result.headers, result.rows, _text_columns(ctx, result.headers))]
    if result.duplicates:
        sheets.append(
            SheetSpec(
                i18n.t("merge.sheet_duplicates"),
                [i18n.t("merge.dup_key"), i18n.t("merge.dup_kept"), i18n.t("merge.dup_dropped")],
                [[d.key, d.kept, "；".join(d.dropped)] for d in result.duplicates],
                {i18n.t("merge.dup_key")},
            )
        )
    write_xlsx(path, sheets)
    merged_id = ctx.jobs.put(result.to_table())
    return {
        "merged_id": merged_id,
        "headers": result.headers,
        "preview": result.rows[:20],
        "row_count": len(result.rows),
        "input_rows": result.total_input_rows,
        "duplicates": [asdict(d) for d in result.duplicates],
        "output": output_payload(ctx, path, folder),
    }
