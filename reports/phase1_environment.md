# Phase 1 - Environment Snapshot

Recorded on the development machine so the setup is reproducible and any
interviewer can see exactly what the project was built against.

## Interpreter and virtual environment

| Item | Value |
| --- | --- |
| Base interpreter | `C:\Python314\python.exe` |
| Python version | 3.14.5 |
| Virtual environment | `.venv/` (project-local, gitignored) |
| Activation (PowerShell) | `.\.venv\Scripts\Activate.ps1` |
| Invoke without activating | `.\.venv\Scripts\python.exe <script>` |

## Installed packages (from requirements.txt)

| Package | Version |
| --- | --- |
| pandas | 3.0.6 |
| numpy | 2.5.3 |
| matplotlib | 3.11.2 |
| seaborn | 0.13.2 |
| SQLAlchemy | 2.1.1 |
| PyMySQL | installed, imports cleanly |
| openpyxl | 3.1.5 |
| jupyter + ipykernel | installed, imports cleanly |

All packages installed successfully on Python 3.14 - no compatibility fallback
was required.

## MySQL

| Item | Value |
| --- | --- |
| Server version | MySQL 8.0 (legacy 5.6 also present on this machine) |
| Windows service | `MySQL80` - **RUNNING** |
| Service name to control | `sc query MySQL80` |
| Primary server path | `C:\Program Files\MySQL\MySQL Server 8.0\` |
| Client binary | `C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe` |
| On PATH? | **No** - use the full path, or add `...\MySQL Server 8.0\bin` to PATH |
| GUI | MySQL Workbench 8.0 CE |
| Python driver | PyMySQL (pure Python, no C compiler needed) |

Credentials are **not** stored in the repository. Copy `.env.example` to `.env`
and fill in the local MySQL user/password before running any database script.

## Dataset

| Item | Value |
| --- | --- |
| Provider | Cricsheet - <https://cricsheet.org/downloads/> |
| Collection | `ipl_male_json.zip` (men's Indian Premier League) |
| Download URL | `https://cricsheet.org/downloads/ipl_male_json.zip` |
| Archive saved to | `data/raw/ipl_male_json.zip` (gitignored) |
| Extracted to | `data/raw/ipl_json/` - 1,243 match JSON files (gitignored) |
| Total deliveries | 295,732 |
| Seasons | 2008 - 2026 (19 seasons) |

## How the environment was set up

```bash
# 1. Create the virtual environment
C:\Python314\python.exe -m venv .venv

# 2. Install dependencies
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt

# 3. Fetch the raw dataset
.venv\Scripts\python.exe scripts\download_data.py

# 4. Validate it
.venv\Scripts\python.exe scripts\validate_dataset.py
```

## Notes carried into Phase 2

- MySQL 8.0 is already running, so Phase 5 only needs credentials in `.env`.
- The `mysql.exe` client is not on PATH; database setup commands will use the
  full path or the SQLAlchemy/PyMySQL route from Python.
- 3.14 is newer than the versions most tutorials assume. Pinning the versions
  above in `requirements.txt` keeps the project reproducible.
