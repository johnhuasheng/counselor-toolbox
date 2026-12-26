<div align="center">

# 🧰 Counselor Toolbox

**An offline, privacy-first desktop helper for student counselors and student-affairs staff — let the computer do the repetitive work of collecting, merging and checking spreadsheets, chasing late submissions, generating documents and organizing files.**

Your data stays on your computer · No network · No installation · Chinese and English UI

[Download](#-download--use) · [中文](README.md) · [User manual (Chinese)](docs/用户手册.md)

[![CI](https://github.com/YOUR_GITHUB_NAME/counselor-toolbox/actions/workflows/ci.yml/badge.svg)](https://github.com/YOUR_GITHUB_NAME/counselor-toolbox/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

</div>

> 📸 **Screenshot placeholder** — put screenshots into `docs/screenshots/` before publishing.

![Home](docs/screenshots/home.png)

## ✨ Features

| Feature | What it does |
|---|---|
| 👥 **Student roster** | Import from Excel/CSV (header rows not on line 1 and merged cells are handled), browse by grade/class, search, add/edit/delete. Student and parent phone numbers and ID numbers are encrypted. |
| 🧩 **Merge sheets** | Columns named differently in each file are matched automatically; uncertain matches are flagged for you to confirm. Duplicate submissions keep the latest row. |
| ✅ **Submission check** | Compare collected sheets with the roster, list who is missing and produce a reminder message ready to paste into a group chat. |
| 📄 **Batch documents** | Put `{{Name}}`-style placeholders in a Word template and generate one document per student, optionally converted to PDF. |
| 🗂️ **Organize files** | Detect student IDs/names in messy file names, rename to "ID-Name-Material", file by class, and list who has not submitted. Originals are never touched. |
| ⏰ **Deadlines** | Track tasks and see urgent/overdue reminders whenever you open the app. |
| 🏆 **Scoring calculator** | Configure weights and bonus/penalty rules to match your institution, compute totals and rankings, export a publishable sheet (with optional masking). Rules can be shared as JSON. |
| 📝 **Student records** | Encrypted timeline of talks, leave and attendance records per student. |
| 💾 **Backup & migration** | One password-protected backup file to move everything to a new computer. |

Everything institution-specific — weights, criteria, column names, templates, reminder text — is configurable.

## 🔒 Privacy

- Data is stored **only on your computer**. The app makes no network requests, uploads nothing and has no telemetry; the UI loads no external resources.
- Sensitive fields (student and parent phones, ID number, notes, counseling/leave records) are **encrypted at rest**.
- Exports can **mask** sensitive values (e.g. only the last 4 digits of an ID number).
- **Logs contain no personal data**: no URLs, no cell contents; long digit sequences are scrubbed.
- All sample data in this repository is **randomly generated** and fictional.

See [docs/DECISIONS.md](docs/DECISIONS.md) (Chinese) for the technical details.

## 📥 Download & use

1. Download the file for your system from [Releases](https://github.com/YOUR_GITHUB_NAME/counselor-toolbox/releases/latest): `CounselorToolbox-windows-x64.exe`, `CounselorToolbox-macos-arm64.zip` (Apple Silicon), `CounselorToolbox-macos-x64.zip` (Intel) or `CounselorToolbox-linux-x64.tar.gz`; unzip/extract on macOS and Linux.
2. Double-click it. A console window appears and your browser opens the toolbox a few seconds later.
3. Close the console window to quit.
4. **Quick launch**: on the home page or in Settings → Quick launch, create a desktop / Start-menu shortcut with the toolbox icon in one click. On Windows it also sets the keyboard shortcut **Ctrl + Alt + F**, which opens the toolbox from anywhere.

The UI language can be switched at the bottom of the sidebar. Portable mode: create a folder named `CounselorToolbox-data` next to the executable and data will be stored there.

## 🛠️ Run from source

Requires Python 3.10+.

```bash
git clone https://github.com/YOUR_GITHUB_NAME/counselor-toolbox.git
cd counselor-toolbox
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
python -m counselor_toolbox      # run
python -m pytest                 # tests
ruff check .                     # lint
python scripts/build.py          # build a single-file executable into dist/
```

## 🤝 Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and the [Code of Conduct](CODE_OF_CONDUCT.md). **Never attach real student data to issues** — use `scripts/generate_sample_data.py` to create fictional data instead.

## 📄 License

[MIT](LICENSE)
