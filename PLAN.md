# 辅导员工具箱 · 开发计划（PLAN）

## 1. 技术栈

| 层 | 选择 | 说明 |
|---|---|---|
| 语言 | Python 3.10+ | 生态成熟，表格/文档库齐全 |
| Web 后端 | FastAPI + Uvicorn | 只监听 `127.0.0.1`，启动后自动打开浏览器 |
| 前端 | 原生 HTML/CSS/JS（ES Modules），无构建步骤，无 CDN | 离线可用，打包简单 |
| 表格读写 | openpyxl（xlsx）、xlrd（老式 xls）、标准库 csv | 不使用 pandas，见 DECISIONS.md D-02 |
| Word | python-docx + 自研占位符替换 | 支持中文/带空格的占位符，见 D-04 |
| PDF 转换 | 本机 Microsoft Word（Windows）或 LibreOffice（全平台），自动检测 | 没有时给出友好提示 |
| 存储 | SQLite（标准库 sqlite3） | 敏感字段用 Fernet（AES-128-CBC + HMAC）加密 |
| 备份 | scrypt 派生密钥 + AES-256-GCM | 用户自设密码 |
| 国际化 | JSON 词条文件（zh-CN / en），前后端共用 | |
| 打包 | PyInstaller `--onefile` | Windows / macOS / Linux 由 GitHub Actions 构建 |
| 质量 | pytest、ruff | CI 中三平台运行 |

## 2. 目录结构

```
.
├─ src/counselor_toolbox/
│  ├─ __main__.py          # 程序入口：选端口→启动服务→打开浏览器；--pick-folder 子模式
│  ├─ app.py               # FastAPI 应用工厂、安全中间件、异常→友好提示
│  ├─ paths.py             # 数据目录、输出目录、资源目录（兼容 PyInstaller）
│  ├─ errors.py            # UserError（带 i18n 词条键）
│  ├─ i18n.py              # 词条加载与翻译
│  ├─ logging_setup.py     # 日志 + 敏感信息清洗过滤器
│  ├─ security/crypto.py   # 本地字段加密、备份包加密
│  ├─ security/masking.py  # 脱敏规则
│  ├─ storage/db.py        # SQLite 连接与迁移
│  ├─ storage/settings.py  # 设置读写（默认值来自 resources/defaults）
│  ├─ core/                # 纯业务逻辑（不依赖 Web，可单测）
│  │  ├─ table_io.py       # 健壮读取 Excel/CSV（表头定位、合并单元格、编码）
│  │  ├─ columns.py        # 列名归一化与匹配
│  │  ├─ roster.py         # 学生名单
│  │  ├─ merge.py          # 多表合并
│  │  ├─ submission.py     # 提交核对与催交文本
│  │  ├─ docgen.py         # Word 模板批量生成
│  │  ├─ pdf.py            # docx→pdf
│  │  ├─ organizer.py      # 文件批量重命名/归档
│  │  ├─ deadlines.py      # 截止日期看板
│  │  ├─ scoring.py        # 可配置评分（第二阶段）
│  │  ├─ records.py        # 学生记录（第二阶段）
│  │  └─ backup.py         # 备份与迁移（第二阶段）
│  ├─ api/                 # 每个功能一个路由文件，只做参数转换
│  └─ resources/
│     ├─ i18n/zh-CN.json, en.json
│     ├─ defaults/         # 列名别名、默认设置、评分配置示例（业务规则与代码分离）
│     └─ static/           # 前端页面
├─ tests/                  # pytest
├─ scripts/                # 样例数据生成、打包脚本
├─ examples/               # 随机生成的演示数据（全部虚构）
├─ docs/                   # 用户手册、DECISIONS、截图占位
├─ packaging/              # PyInstaller spec
└─ .github/                # CI、Issue/PR 模板
```

## 3. 数据模型（SQLite）

| 表 | 字段 | 加密字段 |
|---|---|---|
| `students` | student_id (PK), name, gender, grade, class_name, major, dormitory, phone_enc, id_number_enc, notes_enc, extra_enc(JSON), created_at, updated_at | 手机号、证件号、备注、其他列 |
| `tasks` | id, title, description, due_at, done, done_at, created_at | — |
| `settings` | key (PK), value(JSON) | — |
| `scoring_configs` | id, name, config_json, updated_at | — |
| `records` | id, student_id, kind(talk/leave/attendance/other), occurred_on, end_on, title_enc, content_enc, created_at, updated_at | 标题、内容 |
| `meta` | key, value（schema 版本） | — |

姓名、学号、班级不加密：它们是搜索与匹配的主键，且属于校内公开信息；其余敏感信息全部加密。

临时数据（上传的表格、合并中间结果、模板）只保存在内存中，2 小时后或程序退出时清除，不落盘。

## 4. 模块划分与接口

- `core/*` 纯函数/类，输入输出为 Python 对象，单测覆盖。
- `api/*` 把 HTTP 请求转换成 core 调用；所有异常统一由 `app.py` 转成 `{"error": {"code", "message"}}`。
- 前端每个页面一个 JS 文件，通过 `api()` 调用后端，通过 `t()` 取文案。

## 5. 实现顺序

1. 骨架：paths / i18n / errors / 日志 / 加密 / DB / 设置 / 应用工厂 / 安全中间件 + 样例数据脚本
2. 表格读取（table_io、columns）→ 学生名单管理
3. 多表合并 → 提交核对与催交
4. 批量生成文档（含 PDF）→ 文件批量整理
5. 截止日期看板
6. 前端全部页面 + 中英文词条
7. 第一阶段整体自查、本地打包验证
8. 第二阶段：评分计算器 → 学生记录 → 备份迁移
9. 开源文档、CI、Release 工作流、最终总结

每步：单元测试通过 → 用 examples/ 实跑 → git commit。
