"""基础设施：i18n、加密、脱敏、日志清洗、数据库。"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

import pytest

from counselor_toolbox import i18n
from counselor_toolbox.errors import UserError
from counselor_toolbox.logging_setup import SensitiveScrubber, scrub
from counselor_toolbox.paths import resource_dir
from counselor_toolbox.security.crypto import FieldCipher, decrypt_backup, encrypt_backup
from counselor_toolbox.security.masking import mask_id_number, mask_name, mask_phone

SRC = Path(__file__).resolve().parent.parent / "src" / "counselor_toolbox"


def _load(lang: str) -> dict[str, str]:
    return json.loads((resource_dir() / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))


def test_i18n_files_have_same_keys() -> None:
    zh, en = _load("zh-CN"), _load("en")
    assert set(zh) == set(en), set(zh) ^ set(en)
    assert all(v.strip() for v in zh.values()) and all(v.strip() for v in en.values())


def test_every_key_used_in_code_exists() -> None:
    """后端用到的词条（UserError 键与 t() 调用）以及前端 t('...') 都必须在词条文件里。"""
    zh = _load("zh-CN")
    pattern = re.compile(r"""(?:UserError\(|\bt\(|i18n\.t\(|new_output_dir\()\s*["']([a-z_]+\.[a-z0-9_.]+)["']""")
    used: set[str] = set()
    for path in list(SRC.rglob("*.py")) + list((SRC / "resources" / "static").rglob("*.js")):
        used.update(pattern.findall(path.read_text(encoding="utf-8")))
    assert used, "no keys found — pattern broken?"
    missing = sorted(k for k in used if k not in zh)
    assert not missing, missing


def test_translate_with_params_and_fallback() -> None:
    assert i18n.t("roster.total", count=3) == "共 3 人"
    assert i18n.t("roster.total", lang="en", count=3) == "3 students"
    assert i18n.t("no.such.key") == "no.such.key"
    # 用户模板写错变量名不会崩溃
    assert i18n.safe_format("{count}人{oops}", count=2) == "2人{oops}"


def test_field_cipher_roundtrip(tmp_path: Path) -> None:
    key_path = tmp_path / "key.bin"
    cipher = FieldCipher.load_or_create(key_path, database_exists=False)
    token = cipher.encrypt("10000001111")
    assert token and "10000001111" not in token
    assert cipher.decrypt(token) == "10000001111"
    assert cipher.encrypt("") is None and cipher.decrypt(None) == ""
    # 重新加载同一密钥仍可解密
    assert FieldCipher.load_or_create(key_path, database_exists=True).decrypt(token) == "10000001111"


def test_missing_key_with_existing_db_is_reported(tmp_path: Path) -> None:
    with pytest.raises(UserError) as err:
        FieldCipher.load_or_create(tmp_path / "key.bin", database_exists=True)
    assert err.value.key == "errors.key_missing"


def test_backup_encryption() -> None:
    blob = encrypt_backup(b"hello data", "secret123")
    assert b"hello" not in blob
    assert decrypt_backup(blob, "secret123") == b"hello data"
    with pytest.raises(UserError) as err:
        decrypt_backup(blob, "wrong-pass")
    assert err.value.key == "errors.backup_wrong_password"
    with pytest.raises(UserError):
        decrypt_backup(b"not a backup", "secret123")
    with pytest.raises(UserError):
        encrypt_backup(b"x", "123")


def test_masking() -> None:
    assert mask_id_number("990101200001011234") == "**************1234"
    assert mask_phone("10012345678") == "100****5678"
    assert mask_name("张三") == "张*"
    assert mask_name("欧阳小明") == "欧**明"


def test_log_scrubber_removes_numbers_and_email() -> None:
    assert "990101200001011234" not in scrub("id=990101200001011234")
    assert "10012345678" not in scrub("phone 10012345678")
    assert "a@b.com" not in scrub("mail a@b.com")
    record = logging.LogRecord("x", logging.INFO, __file__, 1, "student %s", ("2023010101",), None)
    SensitiveScrubber().filter(record)
    assert "2023010101" not in record.getMessage()


def test_user_error_repr_hides_params() -> None:
    err = UserError("errors.student_exists", student_id="2023010101")
    assert "2023010101" not in repr(err)
