# CLAUDE.md — 项目长期上下文

## 项目目标
「辅导员工具箱」：本地运行的桌面工具（本地 Web 界面），帮助辅导员 / 学生事务老师处理重复性事务。
开源（MIT），不绑定任何学校：评分权重、评选条件、字段名、文档模板全部由用户配置。
目标用户只会 Excel 和聊天软件：开箱即用、零配置、全中文、步骤少、报错通俗。

## 硬性约束（任何改动都不能违反）
1. 隐私优先：数据只存本地；不联网、不上传、无遥测。敏感字段（证件号、电话、家庭情况、谈话记录等）加密存储；导出可选脱敏；日志不得出现敏感信息（不记录请求 URL、不记录单元格内容、异常只记类型和堆栈位置）。
2. 离线可用：运行时不依赖网络；前端不引用任何 CDN。
3. 跨平台：Windows 为主，兼顾 macOS / Linux；PyInstaller 单文件可执行。
4. 国际化：界面文字全部走 i18n（`src/counselor_toolbox/resources/i18n/*.json`），默认 zh-CN，提供 en。新增文案必须同时加入两个文件（有测试检查键一致）。
5. 仓库内绝无真实个人数据：样例只能由 `scripts/generate_sample_data.py` 随机生成。

## 代码规范
- Python 3.10+，全部函数带类型标注；`ruff check` 必须通过。
- 业务逻辑放 `core/`（不依赖 FastAPI），API 层只做参数转换。
- 学校相关规则（列名别名、提醒模板、紧急程度阈值、评分规则）放 `resources/defaults/` 或用户设置，不写死在代码。
- 面向用户的错误一律抛 `UserError("errors.xxx", **params)`，文案在 i18n 文件里。
- 原始文件永不修改：文件整理一律复制到新目录。
- 上传内容只保存在内存（`jobs.py`），不写临时文件。
- 测试：`.venv/Scripts/python -m pytest`；检查：`.venv/Scripts/python -m ruff check .`

## 常用命令
- 运行：`.venv/Scripts/python -m counselor_toolbox`（需 `pip install -e .`）
- 生成样例：`.venv/Scripts/python scripts/generate_sample_data.py`
- 打包：`.venv/Scripts/python scripts/build.py`

## 当前进度
- [x] 骨架（路径/i18n/加密/DB/安全中间件）
- [x] 1 学生名单管理
- [x] 2 多表格自动合并
- [x] 3 提交核对与催交
- [x] 4 批量生成文档
- [x] 5 文件批量整理
- [x] 6 截止日期看板
- [x] 前端界面
- [x] 第一阶段自查 + 本地打包
- [x] 7 可配置评分计算器
- [x] 8 学生记录
- [x] 9 数据备份与迁移
- [x] 开源文档 / CI / Release
