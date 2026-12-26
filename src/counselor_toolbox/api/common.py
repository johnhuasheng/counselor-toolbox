"""各路由共用的小工具。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import Request, UploadFile

from .. import i18n
from ..context import AppContext
from ..core.table_io import Table, concat_tables, read_tables
from ..errors import UserError

MAX_UPLOAD_BYTES = 50 * 1024 * 1024


def get_ctx(request: Request) -> AppContext:
    ctx: AppContext = request.app.state.ctx
    return ctx


async def read_upload(file: UploadFile) -> bytes:
    data = await file.read()
    if len(data) > MAX_UPLOAD_BYTES:
        raise UserError("errors.file_too_large", name=file.filename or "", size=MAX_UPLOAD_BYTES // 1024 // 1024)
    return data


def has_key_column(ctx: AppContext, table: Table) -> bool:
    """表格里有没有学号列或姓名列（用来判断一个工作表是不是"学生数据表"，而不是填表说明之类）。"""
    aliases = ctx.aliases()
    return aliases.find_column(table.headers, "student_id") is not None or (
        aliases.find_column(table.headers, "name") is not None
    )


async def read_upload_tables(ctx: AppContext, file: UploadFile) -> list[Table]:
    """读取文件中所有含学号/姓名列的工作表（常见：一个工作簿里每个班一个工作表）；
    "填表说明"这类没有学号/姓名列的工作表跳过。一个都没有时退回到第一个工作表，由后续步骤给出提示。"""
    data = await read_upload(file)
    tables = read_tables(data, file.filename or "file.xlsx", ctx.aliases().all_aliases())
    keyed = [t for t in tables if has_key_column(ctx, t)] or tables[:1]
    skipped = [t.sheet_name for t in tables if t not in keyed]
    for t in keyed:
        t.other_sheets = skipped
    return keyed


async def read_upload_table(ctx: AppContext, file: UploadFile) -> Table:
    """读取一个表格。有多个含学号/姓名列的工作表时上下合并成一个；
    合并后的表格没有班级列时，用工作表名补一列"班级"（用户可在映射步骤中改为不导入）。"""
    tables = await read_upload_tables(ctx, file)
    if len(tables) == 1:
        return tables[0]
    has_class = any(ctx.aliases().find_column(t.headers, "class_name") is not None for t in tables)
    table = concat_tables(tables, None if has_class else ctx.field_labels().get("class_name", "班级"))
    table.other_sheets = tables[0].other_sheets
    return table


async def read_upload_sheets(ctx: AppContext, file: UploadFile) -> list[Table]:
    """合并、核对用：每个含学号/姓名列的工作表各自作为一个表格，来源名写成"文件名 · 工作表名"。"""
    tables = await read_upload_tables(ctx, file)
    if len(tables) > 1:
        for t in tables:
            t.source_name = f"{t.source_name} · {t.sheet_name}"
    return tables


def sheet_notice(table: Table) -> str | None:
    """告诉用户读取了哪些工作表、跳过了哪些（仅在文件有多个工作表时）。"""
    parts = []
    if len(table.combined_sheets) > 1:
        parts.append(i18n.t("common.sheets_combined", name=table.source_name, count=len(table.combined_sheets),
                            sheets="、".join(table.combined_sheets)))
    if table.other_sheets:
        parts.append(i18n.t("common.sheets_skipped", sheets="、".join(table.other_sheets)))
    return " ".join(parts) or None


def output_payload(ctx: AppContext, path: Path, folder: Path | None = None) -> dict[str, Any]:
    """返回给前端的导出结果：下载令牌 + 所在文件夹令牌 + 可读路径。"""
    folder = folder or path.parent
    return {
        "file_token": ctx.outputs.register(str(path)) if path.is_file() else None,
        "folder_token": ctx.outputs.register(str(folder)),
        "file_name": path.name,
        "path": str(path),
    }


def preview_rows(table: Table, limit: int = 5) -> list[list[str]]:
    return [row[: len(table.headers)] for row in table.rows[:limit]]
