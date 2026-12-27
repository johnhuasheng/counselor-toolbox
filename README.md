# 辅导员工具箱

在本地整理学生事务材料，按名单核对收交情况、合并表格、批量生成文档，并用虚构样例练习工作流程。

[手机与电脑浏览](https://johnhuasheng.github.io/project-gallery/counselor-toolbox/) · [作品目录](https://johnhuasheng.github.io/project-gallery/)

## 从这里开始

- [使用手册](https://github.com/johnhuasheng/counselor-toolbox/blob/main/docs/%E7%94%A8%E6%88%B7%E6%89%8B%E5%86%8C.md)
- [样例说明](https://github.com/johnhuasheng/counselor-toolbox/blob/main/examples/README.md)
- [程序源码](https://github.com/johnhuasheng/counselor-toolbox/tree/main/src)

手机可阅读说明并查看项目资料。完整功能需要在电脑上安装依赖或连接相应设备。

---

## 原项目文档

<div align="center">

# 🧰 辅导员工具箱

**给辅导员、学生事务老师的本地办公助手 —— 把收表、合表、催交、批量出文档、整理文件这些重复活交给电脑。**

数据只存在你自己的电脑上 · 不联网 · 不用安装 · 全中文

[下载](#-下载与使用) · [用户手册](docs/用户手册.md) · [English](README_en.md) · [常见问题](docs/用户手册.md#常见问题)

<!-- 发布前请把下面徽章里的 YOUR_GITHUB_NAME 换成你的 GitHub 用户名 -->
[![CI](https://github.com/YOUR_GITHUB_NAME/counselor-toolbox/actions/workflows/ci.yml/badge.svg)](https://github.com/YOUR_GITHUB_NAME/counselor-toolbox/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

</div>

> 📸 **截图占位**：发布前请把界面截图放到 `docs/screenshots/` 并替换下面的图片路径。

![首页截图](docs/screenshots/home.png)

---

## ✨ 能做什么

| 功能 | 解决的问题 |
|---|---|
| 👥 **学生名单管理** | 从 Excel / CSV 一键导入名单（表头不在第一行、有合并单元格也没关系），按年级、班级分组查看，搜索、增删改。本人及父母手机号、证件号自动加密保存。 |
| 🧩 **多表格自动合并** | 各班交上来的表格列名不一样（"学号" / "学生学号"）、顺序不一样？自动识别同一列，拿不准的会让你确认；同一个学生重复提交时保留最新的一条。 |
| ✅ **提交核对与催交** | 把收上来的表格和名单一比，立刻知道谁没交，并生成可直接粘贴到微信群 / QQ 群的催交消息（支持按班级分行、@姓名）。 |
| 📄 **批量生成文档** | 在 Word 模板里写 `{{姓名}}`、`{{学号}}`，一次生成全班的证明、通知书、表格，可选同时转 PDF。 |
| 🗂️ **文件批量整理** | 学生交来的文件命名五花八门？自动识别学号 / 姓名，统一改名为"学号-姓名-材料名"，按班级归档，并列出谁还没交。原文件不动。 |
| ⏰ **截止日期看板** | 记下各项任务的截止时间，按紧急程度排好，打开程序就能看到快到期 / 已逾期的提醒。 |
| 🏆 **评分计算器** | 按你们学校的综测 / 奖学金文件设置权重和加扣分规则，自动算总分、排名，导出公示表（可对学号、姓名打码）。规则可以导出分享给同事。 |
| 📝 **学生记录** | 谈心谈话、请假、考勤记录按学生形成时间线，内容全部加密保存。 |
| 💾 **备份与迁移** | 一个密码加密的备份文件，换电脑、工作交接时导入即可。 |

所有"学校相关"的东西 —— 评分权重、评选条件、列名、文档模板、提醒文字 —— 都可以自己配置，不绑定任何学校。

## 🔒 隐私承诺

- **数据只存在本机**。程序不联网、不上传任何内容、没有任何统计或遥测；界面不引用任何外部网站资源，断网也能正常使用。
- **敏感信息加密保存**：手机号（含父母手机号）、证件号、备注、谈话 / 请假记录等使用 AES 加密存储；单独拷走数据库文件看不到这些内容。
- **导出可脱敏**：导出名单时默认把证件号、手机号打码（如证件号只显示后 4 位）。
- **日志里没有个人信息**：日志不记录访问地址、不记录表格内容，长数字会被自动替换为 `***`。
- **原始文件永不修改**：整理文件一律复制到新文件夹。
- 本仓库中所有示例数据均由脚本**随机生成**，人名、学号、证件号、手机号都是虚构的（证件号以 99 开头、手机号以 100 开头，不可能与真实号码重复）。

技术细节见 [docs/DECISIONS.md](docs/DECISIONS.md)。

## 📥 下载与使用

1. 打开本项目的 [Releases 页面](https://github.com/YOUR_GITHUB_NAME/counselor-toolbox/releases/latest)，按你的电脑下载一个文件：
   - Windows：`CounselorToolbox-windows-x64.exe`
   - macOS（M 系列芯片）：`CounselorToolbox-macos-arm64.zip`（双击解压）
   - macOS（Intel 芯片）：`CounselorToolbox-macos-x64.zip`（双击解压）
   - Linux：`CounselorToolbox-linux-x64.tar.gz`
2. **双击运行**，不需要安装。会出现一个黑色窗口，几秒后浏览器自动打开工具箱界面。
3. 用完后**关闭黑色窗口**即可退出。
4. **以后更快地打开**：在首页或"设置 → 快捷启动"里点一下，就能在桌面和开始菜单创建带图标的快捷方式；Windows 上还会设置快捷键 **Ctrl + Alt + F**，在任何地方按下它就能打开工具箱。

> 第一次用？首页有"载入演示数据"按钮，可以先用虚构数据把每个功能点一遍。
> 详细步骤（包括 Windows "已保护你的电脑"、macOS "无法验证开发者"的处理）见 [用户手册](docs/用户手册.md)。

**想放在 U 盘里随身带？** 在程序旁边新建一个名为 `CounselorToolbox-data` 的文件夹，数据就会保存到这里（便携模式）。

## 🛠️ 从源码运行（开发者）

需要 Python 3.10 或更高版本。

```bash
git clone https://github.com/YOUR_GITHUB_NAME/counselor-toolbox.git
cd counselor-toolbox
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"

python -m counselor_toolbox             # 启动
python -m pytest                        # 运行测试
ruff check .                            # 代码检查
python scripts/generate_sample_data.py  # 重新生成 examples/ 下的虚构示例数据
python scripts/build.py                 # 打包成单文件可执行程序（输出到 dist/）
```

启动参数：`--port 8765` 指定端口，`--no-browser` 不自动打开浏览器，`--data-dir 路径` 指定数据目录。

项目结构、技术选型见 [PLAN.md](PLAN.md) 与 [docs/DECISIONS.md](docs/DECISIONS.md)，后续计划见 [ROADMAP.md](ROADMAP.md)。

## 🤝 参与贡献

欢迎提交问题和改进！请先阅读 [CONTRIBUTING.md](CONTRIBUTING.md) 和 [行为准则](CODE_OF_CONDUCT.md)。

**提交问题时请千万不要附上真实的学生信息**，可以用 `scripts/generate_sample_data.py` 生成的虚构数据复现问题。

## 📄 许可证

[MIT](LICENSE) —— 可以免费使用、修改和分发，包括在学校内部部署。
