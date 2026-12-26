from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from counselor_toolbox import i18n
from counselor_toolbox.app import create_app
from counselor_toolbox.context import AppContext
from counselor_toolbox.core.columns import AliasBook
from counselor_toolbox.paths import resource_dir
from counselor_toolbox.sample_data import write_examples

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def _isolate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """所有测试都使用临时数据目录，绝不触碰真实用户数据。"""
    monkeypatch.setenv("COUNSELOR_TOOLBOX_HOME", str(tmp_path / "home"))
    i18n.set_language("zh-CN")
    yield
    i18n.set_language("zh-CN")


@pytest.fixture(scope="session")
def examples(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """每次测试都用脚本重新生成样例，验证生成器本身也是可用的。"""
    out = tmp_path_factory.mktemp("examples")
    write_examples(out)
    return out


@pytest.fixture()
def aliases() -> AliasBook:
    data = json.loads((resource_dir() / "defaults" / "column_aliases.json").read_text(encoding="utf-8"))
    return AliasBook.from_config(data)


@pytest.fixture()
def ctx(tmp_path: Path) -> Iterator[AppContext]:
    context = AppContext.open(tmp_path / "data")
    yield context
    context.db.close()


@pytest.fixture()
def client(ctx: AppContext) -> TestClient:
    return TestClient(create_app(ctx))
