"""应用上下文：把数据库、加密器、设置、临时工作区等组装在一起，供各个 API 使用。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from . import i18n
from .core.columns import AliasBook
from .core.deadlines import TaskRepo
from .core.roster import RosterRepo
from .jobs import JobStore, OutputRegistry
from .paths import default_output_dir
from .security.crypto import FieldCipher
from .storage.db import Database
from .storage.settings import SettingsStore, load_default_file

DB_FILE = "toolbox.db"
KEY_FILE = "key.bin"


@dataclass
class AppContext:
    data_dir: Path
    db: Database
    cipher: FieldCipher
    settings: SettingsStore
    jobs: JobStore = field(default_factory=JobStore)
    outputs: OutputRegistry = field(default_factory=OutputRegistry)
    shutdown: Callable[[], None] | None = None

    @classmethod
    def open(cls, data_dir: Path) -> AppContext:
        data_dir.mkdir(parents=True, exist_ok=True)
        db_path = data_dir / DB_FILE
        cipher = FieldCipher.load_or_create(data_dir / KEY_FILE, database_exists=db_path.exists())
        db = Database(db_path)
        ctx = cls(data_dir=data_dir, db=db, cipher=cipher, settings=SettingsStore(db))
        i18n.set_language(str(ctx.settings.get("language", i18n.DEFAULT_LANG)))
        return ctx

    # ------------------------------------------------------------ 便捷访问

    @property
    def roster(self) -> RosterRepo:
        return RosterRepo(self.db, self.cipher)

    @property
    def tasks(self) -> TaskRepo:
        return TaskRepo(self.db)

    def aliases(self) -> AliasBook:
        defaults = load_default_file("column_aliases.json")
        custom = self.settings.get("column_aliases")
        if not custom:
            return AliasBook.from_config(defaults)
        # 用户改过别名表时，以用户的为准；新版本新增的字段组（如父母手机号）从默认表补上
        groups = dict(custom.get("groups", {}))
        for key, group in defaults["groups"].items():
            groups.setdefault(key, group)
        return AliasBook.from_config({"groups": groups})

    def output_root(self) -> Path:
        configured = str(self.settings.get("output_dir") or "").strip()
        return Path(configured).expanduser() if configured else default_output_dir()

    def new_output_dir(self, feature_key: str) -> Path:
        """为一次导出新建文件夹：输出目录/功能名-时间。"""
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        base = self.output_root() / f"{i18n.t(feature_key)}-{stamp}"
        path = base
        n = 2
        while path.exists():
            path = Path(f"{base}-{n}")
            n += 1
        path.mkdir(parents=True, exist_ok=True)
        return path

    def field_labels(self) -> dict[str, str]:
        """名单字段的显示名（来自别名表的 label，用户可改）。"""
        book = self.aliases()
        labels = {key: book.label(key) for key in book.groups}
        labels["roster_sheet"] = i18n.t("roster.sheet_name")
        return labels
