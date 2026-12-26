"""健壮地读取 Excel / CSV，并写出 xlsx。

真实工作中收到的表格往往不规范，这里专门处理：
- 表头不在第一行（上面有大标题、填表说明）——自动定位表头行；
- 合并单元格——用左上角的值填满整个合并区域；跨两行的表头自动拼接（如"成绩-语文"）；
- CSV 编码（UTF-8 / GBK）与分隔符自动识别；
- 老式 .xls 文件；
- 学号被 Excel 存成数字（2021001.0）——转回 "2021001"。
所有单元格统一转成文本，便于匹配、合并与生成文档。
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..errors import UserError
from .textutil import cell_to_text

MAX_HEADER_SCAN = 20
SUPPORTED_EXTENSIONS = (".xlsx", ".xlsm", ".xls", ".csv", ".txt")

Grid = list[list[str]]
MergedRange = tuple[int, int, int, int]  # (min_row, min_col, max_row, max_col)，均从 0 开始


@dataclass
class Table:
    headers: list[str]
    rows: list[list[str]]
    source_name: str = ""
    sheet_name: str = ""
    header_row: int = 1  # 表头在原文件中的行号（从 1 开始），用于给用户解释
    warnings: list[str] = field(default_factory=list)
    other_sheets: list[str] = field(default_factory=list)  # 同一文件中未读取的其他有数据的工作表
    combined_sheets: list[str] = field(default_factory=list)  # 由多个工作表合并而来时，各工作表名

    def column(self, header: str) -> list[str]:
        idx = self.headers.index(header)
        return [row[idx] if idx < len(row) else "" for row in self.rows]

    def records(self) -> list[dict[str, str]]:
        return [
            {h: (row[i] if i < len(row) else "") for i, h in enumerate(self.headers)} for row in self.rows
        ]


# ---------------------------------------------------------------- 读取原始网格


SheetGrid = tuple[Grid, list[MergedRange], str]  # (网格, 合并单元格, 工作表名)


def _xlsx_grids(data: bytes) -> list[SheetGrid]:
    """读取所有可见且有内容的工作表。"""
    import openpyxl
    try:
        wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True)
    except Exception as exc:  # 损坏、加密、伪装成 xlsx 的文件会抛出各种异常
        raise UserError("errors.file_unreadable") from exc
    result: list[SheetGrid] = []
    for ws in wb.worksheets:
        if getattr(ws, "sheet_state", "visible") != "visible" and len(wb.worksheets) > 1:
            continue
        grid: Grid = _trim([[cell_to_text(v) for v in row] for row in ws.iter_rows(values_only=True)])
        if grid:
            merged: list[MergedRange] = [
                (r.min_row - 1, r.min_col - 1, r.max_row - 1, r.max_col - 1) for r in ws.merged_cells.ranges
            ]
            result.append((grid, merged, ws.title))
    return result


def _xls_grids(data: bytes) -> list[SheetGrid]:
    import xlrd

    try:
        book = xlrd.open_workbook(file_contents=data, formatting_info=True)
    except Exception:
        try:
            book = xlrd.open_workbook(file_contents=data)
        except Exception as exc:
            raise UserError("errors.file_unreadable") from exc
    result: list[SheetGrid] = []
    sheets = book.sheets()
    for sh in sheets:
        if getattr(sh, "visibility", 0) != 0 and len(sheets) > 1:
            continue
        grid: Grid = []
        for r in range(sh.nrows):
            row: list[str] = []
            for c in range(sh.ncols):
                cell = sh.cell(r, c)
                value: Any = cell.value
                if cell.ctype == xlrd.XL_CELL_DATE:
                    try:
                        value = xlrd.xldate.xldate_as_datetime(cell.value, book.datemode)
                    except Exception:
                        value = cell.value
                row.append(cell_to_text(value))
            grid.append(row)
        merged = [(r0, c0, r1 - 1, c1 - 1) for (r0, r1, c0, c1) in getattr(sh, "merged_cells", [])]
        grid = _trim(grid)
        if grid:
            result.append((grid, merged, sh.name))
    return result


def _decode_text(data: bytes) -> str:
    for encoding in ("utf-8-sig", "gb18030", "utf-16"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise UserError("errors.csv_encoding")


def _csv_grid(data: bytes) -> Grid:
    text = _decode_text(data)
    sample = text[:4096]
    try:
        dialect: Any = csv.Sniffer().sniff(sample, delimiters=",\t;，")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    return _trim([[cell_to_text(c) for c in row] for row in reader])


def _trim(grid: Grid) -> Grid:
    """去掉末尾的空行、空列，并把每行补齐到相同长度。"""
    while grid and not any(c.strip() for c in grid[-1]):
        grid.pop()
    if not grid:
        return []
    width = max((max((i + 1 for i, c in enumerate(row) if c.strip()), default=0) for row in grid), default=0)
    return [(row + [""] * width)[:width] for row in grid]


def _fill_merged(grid: Grid, merged: Sequence[MergedRange]) -> None:
    """合并单元格只有左上角有值，用它填满整个区域。"""
    height = len(grid)
    width = len(grid[0]) if grid else 0
    for r0, c0, r1, c1 in merged:
        if r0 >= height or c0 >= width:
            continue
        value = grid[r0][c0]
        for r in range(r0, min(r1, height - 1) + 1):
            for c in range(c0, min(c1, width - 1) + 1):
                grid[r][c] = value


# ---------------------------------------------------------------- 表头定位

_NUMERIC = re.compile(r"^[-+]?\d+(\.\d+)?%?$")
_DATE_LIKE = re.compile(r"^\d{4}[-/.年]\d{1,2}")


def _header_score(row: list[str], known_aliases: set[str]) -> float:
    from .columns import normalize

    values = [c.strip() for c in row if c.strip()]
    if len(values) < 2:
        return 0.0
    if len(set(values)) == 1:  # 合并后的大标题行：所有格子都是同一句话
        return 0.0
    score = 0.0
    for v in values:
        if _NUMERIC.match(v) or _DATE_LIKE.match(v):
            score -= 1.0
        elif len(v) <= 20:
            score += 1.0
        if normalize(v) in known_aliases:
            score += 3.0
    return score / max(1.0, len(row) ** 0.25)


def detect_header_row(grid: Grid, known_aliases: set[str] | None = None) -> int:
    """在前 20 行里找出最像表头的一行（返回从 0 开始的下标）。"""
    known = known_aliases or set()
    best_row, best_score = 0, float("-inf")
    for idx, row in enumerate(grid[:MAX_HEADER_SCAN]):
        score = _header_score(row, known)
        if score > best_score + 1e-9:
            best_row, best_score = idx, score
    return best_row


def _unique_headers(headers: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    result: list[str] = []
    for i, h in enumerate(headers):
        name = h.strip() or f"列{i + 1}"
        if name in seen:
            seen[name] += 1
            name = f"{name}({seen[name]})"
        else:
            seen[name] = 1
        result.append(name)
    return result


def grid_to_table(
    grid: Grid,
    merged: Sequence[MergedRange] = (),
    known_aliases: set[str] | None = None,
    header_row: int | None = None,
) -> Table:
    if not grid:
        raise UserError("errors.file_empty")
    _fill_merged(grid, merged)
    h = detect_header_row(grid, known_aliases) if header_row is None else header_row
    headers = list(grid[h])
    data_start = h + 1
    # 表头单元格纵向合并到下一行 → 这是两行表头，拼接成"上-下"
    if any(r0 == h and r1 > h for r0, _c0, r1, _c1 in merged) and h + 1 < len(grid):
        sub = grid[h + 1]
        headers = [top if (not bottom or bottom == top) else (f"{top}-{bottom}" if top else bottom)
                   for top, bottom in zip(headers, sub, strict=False)]
        data_start = h + 2
    headers = _unique_headers(headers)
    header_norm = [c.strip() for c in grid[h]]
    rows: list[list[str]] = []
    for row in grid[data_start:]:
        cells = [c.strip() for c in row]
        non_empty = [c for c in cells if c]
        if not non_empty:
            continue
        if cells == header_norm:  # 多个表格拼在一起时重复出现的表头
            continue
        if len(non_empty) > 1 and len(set(non_empty)) == 1 and len(non_empty) == len(cells):
            continue  # 横跨整行的合并说明文字
        rows.append(cells)
    return Table(headers=headers, rows=rows, header_row=h + 1)


def read_tables(data: bytes, filename: str, known_aliases: set[str] | None = None) -> list[Table]:
    """读取文件中每一个有内容的工作表（CSV 只有一个），各自定位表头后返回。"""
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise UserError("errors.unsupported_file", name=filename)
    if not data:
        raise UserError("errors.file_empty_named", name=filename)
    try:
        if ext in (".xlsx", ".xlsm"):
            sheets = _xlsx_grids(data)
        elif ext == ".xls":
            sheets = _xls_grids(data)
        else:
            grid = _csv_grid(data)
            sheets = [(grid, [], "")] if grid else []
    except UserError as err:
        if err.key == "errors.file_unreadable":
            raise UserError("errors.file_unreadable_named", name=filename) from err
        raise
    except Exception as exc:  # 兜底：任何解析异常都转为友好提示
        raise UserError("errors.file_unreadable_named", name=filename) from exc
    tables: list[Table] = []
    for grid, merged, sheet_name in sheets:
        try:
            table = grid_to_table(grid, merged, known_aliases)
        except UserError:
            continue  # 只有零星内容、找不到表头的工作表（如"填表说明"）直接跳过
        table.source_name = filename
        table.sheet_name = sheet_name
        tables.append(table)
    if not tables:
        raise UserError("errors.file_empty_named", name=filename)
    return tables


def read_table(
    data: bytes,
    filename: str,
    known_aliases: set[str] | None = None,
    sheet: str | None = None,
    prefer: Callable[[Table], bool] | None = None,
) -> Table:
    """读取一个表格。文件有多个工作表时：指定了 ``sheet`` 就用它；否则用第一个满足 ``prefer``
    的工作表（例如"有学号列"），都不满足时用第一个。其他工作表的名字记在 ``other_sheets`` 中。"""
    tables = read_tables(data, filename, known_aliases)
    chosen = next((t for t in tables if sheet and t.sheet_name == sheet), None)
    if chosen is None and prefer is not None:
        chosen = next((t for t in tables if prefer(t)), None)
    chosen = chosen or tables[0]
    chosen.other_sheets = [t.sheet_name for t in tables if t is not chosen]
    return chosen


def concat_tables(tables: list[Table], sheet_column: str | None = None) -> Table:
    """把结构相近的多个表格（如每个班一个工作表）上下拼成一个；列取并集，按列名对齐。
    ``sheet_column`` 不为空时，新增一列写入各行所在的工作表名（例如工作表名就是班级名）。"""
    headers: list[str] = []
    for t in tables:
        headers += [h for h in t.headers if h not in headers]
    if sheet_column and sheet_column not in headers:
        headers.append(sheet_column)
    else:
        sheet_column = None
    rows: list[list[str]] = []
    for t in tables:
        for record in t.records():
            if sheet_column:
                record[sheet_column] = t.sheet_name
            rows.append([record.get(h, "") for h in headers])
    first = tables[0]
    return Table(
        headers=headers, rows=rows, source_name=first.source_name, sheet_name=first.sheet_name,
        header_row=first.header_row, combined_sheets=[t.sheet_name for t in tables],
    )


def read_table_path(path: Path, known_aliases: set[str] | None = None) -> Table:
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise UserError("errors.file_unreadable_named", name=path.name) from exc
    return read_table(data, path.name, known_aliases)


# ---------------------------------------------------------------- 写出 xlsx

_SAFE_NUMBER = re.compile(r"^-?(0|[1-9]\d{0,9})(\.\d+)?$")


def _excel_value(text: Any) -> Any:
    """看起来是普通数字的写成数字（方便 Excel 计算）；长数字（学号、证件号）保持文本，避免变成科学计数法。"""
    if isinstance(text, (int, float)):
        return text
    s = "" if text is None else str(text)
    if _SAFE_NUMBER.match(s):
        number = float(s)
        return int(number) if number.is_integer() and "." not in s else number
    return s


@dataclass
class SheetSpec:
    title: str
    headers: list[str]
    rows: list[list[Any]]
    text_columns: set[str] = field(default_factory=set)  # 强制按文本写出的列（如学号）


def write_xlsx(path: Path, sheets: Sequence[SheetSpec]) -> Path:
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for spec in sheets:
        ws = wb.create_sheet(title=spec.title[:31] or "Sheet")
        ws.append(spec.headers)
        for cell in ws[1]:
            cell.font = Font(bold=True)
            cell.fill = PatternFill("solid", fgColor="DDEBF7")
            cell.alignment = Alignment(horizontal="center", vertical="center")
        text_idx = {i for i, h in enumerate(spec.headers) if h in spec.text_columns}
        for row in spec.rows:
            ws.append([("" if v is None else str(v)) if i in text_idx else _excel_value(v) for i, v in enumerate(row)])
        for i, header in enumerate(spec.headers, start=1):
            values = [str(header)] + [str(r[i - 1]) for r in spec.rows[:200] if i - 1 < len(r)]
            width = max((sum(2 if ord(ch) > 127 else 1 for ch in v) for v in values), default=8)
            ws.column_dimensions[get_column_letter(i)].width = min(max(width + 2, 8), 60)
        ws.freeze_panes = "A2"
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path
