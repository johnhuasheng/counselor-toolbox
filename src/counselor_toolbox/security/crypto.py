"""加密。

1. 本地字段加密（``FieldCipher``）：数据库中的敏感字段用 Fernet（AES-128-CBC + HMAC-SHA256）加密，
   密钥随机生成，保存在数据目录下的 ``key.bin``，与数据库分开存放。单独拷走数据库文件无法读出敏感信息。
2. 备份包加密（``encrypt_backup`` / ``decrypt_backup``）：用户自设密码，经 scrypt 派生 256 位密钥，
   AES-256-GCM 加密并校验完整性。换电脑时只需备份文件 + 密码。
"""

from __future__ import annotations

import os
import secrets
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from ..errors import UserError

BACKUP_MAGIC = b"CTBK1"
_SALT_LEN = 16
_NONCE_LEN = 12
MIN_PASSWORD_LEN = 6


class FieldCipher:
    def __init__(self, key: bytes) -> None:
        self._fernet = Fernet(key)

    @staticmethod
    def generate_key() -> bytes:
        return Fernet.generate_key()

    @classmethod
    def load_or_create(cls, key_path: Path, database_exists: bool) -> FieldCipher:
        """读取密钥；首次运行时创建。数据库已存在但密钥丢失时给出明确提示，而不是悄悄生成新密钥。"""
        if key_path.exists():
            return cls(key_path.read_bytes().strip())
        if database_exists:
            raise UserError("errors.key_missing", status=500, path=str(key_path))
        key = cls.generate_key()
        key_path.parent.mkdir(parents=True, exist_ok=True)
        key_path.write_bytes(key)
        try:
            os.chmod(key_path, 0o600)
        except OSError:  # pragma: no cover - Windows 上忽略
            pass
        return cls(key)

    def encrypt(self, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        return self._fernet.encrypt(value.encode("utf-8")).decode("ascii")

    def decrypt(self, token: str | None) -> str:
        if not token:
            return ""
        try:
            return self._fernet.decrypt(token.encode("ascii")).decode("utf-8")
        except (InvalidToken, ValueError) as exc:
            raise UserError("errors.decrypt_failed", status=500) from exc


def _derive_key(password: str, salt: bytes) -> bytes:
    kdf = Scrypt(salt=salt, length=32, n=2**15, r=8, p=1)
    return kdf.derive(password.encode("utf-8"))


def encrypt_backup(data: bytes, password: str) -> bytes:
    if len(password) < MIN_PASSWORD_LEN:
        raise UserError("errors.password_too_short", min=MIN_PASSWORD_LEN)
    salt = secrets.token_bytes(_SALT_LEN)
    nonce = secrets.token_bytes(_NONCE_LEN)
    key = _derive_key(password, salt)
    cipher = AESGCM(key).encrypt(nonce, data, BACKUP_MAGIC)
    return BACKUP_MAGIC + salt + nonce + cipher


def decrypt_backup(blob: bytes, password: str) -> bytes:
    if not blob.startswith(BACKUP_MAGIC):
        raise UserError("errors.backup_invalid_file")
    head = len(BACKUP_MAGIC)
    salt = blob[head : head + _SALT_LEN]
    nonce = blob[head + _SALT_LEN : head + _SALT_LEN + _NONCE_LEN]
    cipher = blob[head + _SALT_LEN + _NONCE_LEN :]
    key = _derive_key(password, salt)
    try:
        return AESGCM(key).decrypt(nonce, cipher, BACKUP_MAGIC)
    except InvalidTag as exc:
        raise UserError("errors.backup_wrong_password") from exc
