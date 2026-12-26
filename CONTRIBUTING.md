# 参与贡献

感谢你愿意让辅导员们的工作轻松一点！无论是报告问题、改进文档、补充翻译还是提交代码，都非常欢迎。

## 🚫 第一条规则：绝不提交真实个人数据

- Issue、讨论、Pull Request、测试文件、截图中**不得出现任何真实学生或老师的信息**（姓名、学号、证件号、手机号、成绩、谈话内容等）。
- 需要示例数据时，使用 `scripts/generate_sample_data.py` 或 `counselor_toolbox.sample_data` 生成的虚构数据。
- 截图前请先"载入演示数据"，或把个人信息涂掉。
- 维护者会删除包含真实个人数据的内容。

## 报告问题 / 提建议

请使用 Issue 模板，写清楚：操作系统、程序版本（"设置 → 关于"）、操作步骤、期望结果和实际结果。日志文件位于数据目录的 `logs/app.log`，其中不含个人信息，可以附上。

## 开发环境

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
python -m counselor_toolbox --no-browser   # 启动，复制窗口中的地址打开
python -m pytest                           # 测试
ruff check .                               # 代码检查（提交前必须通过）
```

## 代码约定

- **硬性约束**（任何改动都不能违反）：
  1. 数据只存本地，不联网、不上传、无遥测；前端不得引用任何 CDN 或外部资源。
  2. 敏感字段加密存储；日志中不得出现个人信息（不记录请求 URL、单元格内容、异常消息）。
  3. 界面文字全部走 i18n：新增文案必须**同时**加入 `resources/i18n/zh-CN.json` 和 `en.json`（有测试检查两者键一致、代码中用到的键都存在）。
  4. 原始文件永不修改；上传内容只放内存，不写临时文件。
- Python 3.10+，所有函数带类型标注，`ruff check` 必须通过。
- 业务逻辑放 `core/`（不依赖 FastAPI，方便单元测试）；`api/` 只做参数转换。
- **学校相关的规则不要写死在代码里**：放到 `resources/defaults/` 或用户设置中。
- 面向用户的错误一律 `raise UserError("errors.xxx", **params)`，文案写在 i18n 文件里，用普通老师能看懂的话，并告诉他们怎么办。
- 前端是原生 ES Modules，不需要构建；新页面放 `resources/static/js/pages/`，并在 `app.js` 的 `PAGES` 中注册。
- 做出重要技术取舍时，在 `docs/DECISIONS.md` 追加一条记录。

## 提交 Pull Request

1. Fork 后新建分支，例如 `feat/wps-pdf`、`fix/merge-header`。
2. 为新功能 / 修复补充测试，确保 `pytest` 与 `ruff check .` 通过。
3. 更新 `CHANGELOG.md` 的"未发布"部分；涉及用户操作的改动请同步更新 `docs/用户手册.md`。
4. 按 PR 模板填写说明。

## 发布流程（维护者）

1. 更新 `src/counselor_toolbox/__init__.py` 中的 `__version__` 和 `CHANGELOG.md`。
2. 打标签并推送：`git tag v0.2.0 && git push origin v0.2.0`。
3. GitHub Actions 会自动在 Windows / macOS / Linux 上打包并创建 Release。
