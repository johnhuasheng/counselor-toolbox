"""导出脱敏。规则简单透明：保留首尾少量字符，其余替换为 *。"""

from __future__ import annotations


def mask_id_number(value: str, keep_last: int = 4) -> str:
    """证件号只显示后 4 位，例如 ``**************123X``。"""
    value = (value or "").strip()
    if len(value) <= keep_last:
        return value
    return "*" * (len(value) - keep_last) + value[-keep_last:]


def mask_phone(value: str) -> str:
    """手机号保留前 3 位和后 4 位，例如 ``138****5678``。"""
    value = (value or "").strip()
    if len(value) < 7:
        return "*" * len(value)
    return value[:3] + "*" * (len(value) - 7) + value[-4:]


def mask_name(value: str) -> str:
    """姓名：两个字显示为"张*"，三个字及以上显示为"张*丰"。"""
    value = (value or "").strip()
    if len(value) <= 1:
        return value
    if len(value) == 2:
        return value[0] + "*"
    return value[0] + "*" * (len(value) - 2) + value[-1]


MASKERS = {"id_number": mask_id_number, "phone": mask_phone, "name": mask_name}
