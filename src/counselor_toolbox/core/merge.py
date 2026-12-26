"""多表格合并。

流程分两步，确保"拿不准的地方由用户确认"：
1. ``propose_mapping``：以第一份表的列为基准，逐个判断后续表格的每一列应并入哪一列，
   给出把握程度：exact（列名相同）/ alias（别名表认定同义）/ similar（相似，需用户确认）/ new（新列）。
2. ``merge_tables``：按用户确认后的映射合并；按学号去重，同一学生多次提交时保留最新的一条。
   "最新"的判断：有"提交时间"列且能解析时按时间；否则后提交的文件（修改时间较晚）、同一文件中靠后的行视为较新。
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any

from .columns import AliasBook, normalize, similarity
from .table_io import Table
from .textutil import parse_datetime

SIMILAR_THRESHOLD = 0.6


@dataclass
class ColumnProposal:
    source: str
    target: str  # 建议并入的目标列名（new 时即为自身）
    confidence: str  # exact / alias / similar / new
    needs_confirm: bool
    candidates: list[str] = field(default_factory=list)  # 其他可选的目标列，按相似度排序


@dataclass
class MappingProposal:
    targets: list[str]
    files: list[list[ColumnProposal]]
    dedupe_key: str | None
    time_column: str | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def propose_mapping(tables: list[Table], aliases: AliasBook) -> MappingProposal:
    targets: list[str] = []
    target_groups: dict[str, str | None] = {}
    files: list[list[ColumnProposal]] = []
    for table in tables:
        used: set[str] = set()
        proposals: list[ColumnProposal] = []
        for header in table.headers:
            group = aliases.group_of(header)
            ranked = sorted(
                ((similarity(header, t), t) for t in targets if t not in used), key=lambda x: -x[0]
            )
            candidates = [t for score, t in ranked if score >= 0.3][:5]
            proposal: ColumnProposal | None = None
            for t in targets:
                if t not in used and normalize(t) == normalize(header):
                    proposal = ColumnProposal(header, t, "exact", False, candidates)
                    break
            if proposal is None and group is not None:
                for t in targets:
                    if t not in used and target_groups.get(t) == group:
                        proposal = ColumnProposal(header, t, "alias", False, candidates)
                        break
            if proposal is None and ranked and ranked[0][0] >= SIMILAR_THRESHOLD:
                proposal = ColumnProposal(header, ranked[0][1], "similar", True, candidates)
            if proposal is None:
                name = header
                n = 2
                while name in targets:
                    name = f"{header}({n})"
                    n += 1
                targets.append(name)
                target_groups[name] = group
                # 第一份表的列不需要确认；后续表格新出现的列，若存在相似候选也请用户看一眼
                proposal = ColumnProposal(header, name, "new", bool(files) and bool(candidates), candidates)
            used.add(proposal.target)
            proposals.append(proposal)
        files.append(proposals)
    dedupe_key = next((t for t in targets if target_groups.get(t) == "student_id"), None)
    if dedupe_key is None:
        dedupe_key = next((t for t in targets if target_groups.get(t) == "name"), None)
    time_column = next((t for t in targets if target_groups.get(t) == "submit_time"), None)
    return MappingProposal(targets=targets, files=files, dedupe_key=dedupe_key, time_column=time_column)


@dataclass
class DuplicateInfo:
    key: str
    kept: str  # "文件名 第N行"
    dropped: list[str]


@dataclass
class MergeResult:
    headers: list[str]
    rows: list[list[str]]
    duplicates: list[DuplicateInfo]
    total_input_rows: int
    source_column: str

    def to_table(self) -> Table:
        return Table(headers=list(self.headers), rows=[list(r) for r in self.rows], source_name="merged")


def merge_tables(
    tables: list[Table],
    mappings: list[dict[str, str | None]],
    file_order: list[int] | None = None,
    dedupe_key: str | None = None,
    time_column: str | None = None,
    source_column: str = "来源文件",
) -> MergeResult:
    """按映射合并。

    - ``mappings[i]``：第 i 份表 {原列名: 目标列名}；目标列名为空/None 表示忽略该列。
    - ``file_order``：文件从旧到新的顺序（默认按上传顺序）；用于判断"最新提交"。
    - ``dedupe_key``：去重依据的目标列（一般是学号）；为 None 时不去重。
    """
    order = file_order if file_order is not None else list(range(len(tables)))
    rank = {file_idx: pos for pos, file_idx in enumerate(order)}
    headers: list[str] = []
    for mapping in mappings:
        for target in mapping.values():
            if target and target not in headers:
                headers.append(target)
    headers.append(source_column)

    entries: list[tuple[tuple[Any, ...], dict[str, str], str]] = []
    total = 0
    for file_idx, (table, mapping) in enumerate(zip(tables, mappings, strict=False)):
        for row_idx, record in enumerate(table.records()):
            total += 1
            merged: dict[str, str] = {}
            for src, target in mapping.items():
                if not target:
                    continue
                value = record.get(src, "")
                if value or target not in merged:
                    merged[target] = value
            merged[source_column] = table.source_name
            moment = parse_datetime(merged.get(time_column, "")) if time_column else None
            sort_key = (moment or datetime.min, rank.get(file_idx, file_idx), row_idx)
            where = f"{table.source_name} #{table.header_row + row_idx + 1}"
            entries.append((sort_key, merged, where))

    kept_rows: list[tuple[int, dict[str, str]]] = []
    duplicates: list[DuplicateInfo] = []
    if dedupe_key:
        groups: dict[str, list[int]] = {}
        for i, (_, merged, _) in enumerate(entries):
            key = "".join(merged.get(dedupe_key, "").split())
            if key:
                groups.setdefault(key, []).append(i)
        drop: set[int] = set()
        for key, idxs in groups.items():
            if len(idxs) < 2:
                continue
            latest = max(idxs, key=lambda i: entries[i][0])
            drop.update(i for i in idxs if i != latest)
            duplicates.append(
                DuplicateInfo(key=key, kept=entries[latest][2], dropped=[entries[i][2] for i in idxs if i != latest])
            )
        kept_rows = [(i, e[1]) for i, e in enumerate(entries) if i not in drop]
    else:
        kept_rows = [(i, e[1]) for i, e in enumerate(entries)]
    rows = [[merged.get(h, "") for h in headers] for _, merged in kept_rows]
    return MergeResult(headers, rows, duplicates, total, source_column)
