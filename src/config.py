"""Central project configuration.

Everything the rest of the codebase needs to know about *where* things live and
*which* cricket constants apply is defined here.

All paths are derived from the project root, so the repository contains no
hardcoded absolute paths and can be cloned and run from any location.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# --------------------------------------------------------------------------
# Paths
# --------------------------------------------------------------------------

# src/config.py -> src -> project root
PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
RAW_JSON_DIR = RAW_DIR / "ipl_json"
INTERIM_DIR = DATA_DIR / "interim"
PROCESSED_DIR = DATA_DIR / "processed"
OUTPUT_DIR = DATA_DIR / "output"

NOTEBOOKS_DIR = PROJECT_ROOT / "notebooks"
SQL_DIR = PROJECT_ROOT / "sql"
VISUALIZATIONS_DIR = PROJECT_ROOT / "visualizations"
REPORTS_DIR = PROJECT_ROOT / "reports"
DASHBOARD_DIR = PROJECT_ROOT / "dashboard" / "powerbi"

ALL_DIRECTORIES = (
    RAW_DIR,
    RAW_JSON_DIR,
    INTERIM_DIR,
    PROCESSED_DIR,
    OUTPUT_DIR,
    NOTEBOOKS_DIR,
    VISUALIZATIONS_DIR,
    REPORTS_DIR,
    DASHBOARD_DIR,
)

# Key data files produced / consumed by the pipeline
RAW_ZIP_PATH = RAW_DIR / "ipl_male_json.zip"
MATCHES_RAW_PATH = INTERIM_DIR / "matches_raw.csv"
DELIVERIES_RAW_PATH = INTERIM_DIR / "deliveries_raw.csv"
SQUADS_RAW_PATH = INTERIM_DIR / "squads_raw.csv"
CLEANED_MATCHES_PATH = PROCESSED_DIR / "cleaned_matches.csv"
CLEANED_DELIVERIES_PATH = PROCESSED_DIR / "cleaned_deliveries.csv"
CLEANED_SQUADS_PATH = PROCESSED_DIR / "cleaned_squads.csv"
PLAYERS_DIM_PATH = PROCESSED_DIR / "players.csv"
ENRICHED_DELIVERIES_PATH = PROCESSED_DIR / "deliveries_enriched.csv"
CLEANING_LOG_PATH = REPORTS_DIR / "cleaning_log.md"


def ensure_directories() -> None:
    """Create every project directory that does not already exist."""
    for directory in ALL_DIRECTORIES:
        directory.mkdir(parents=True, exist_ok=True)


# --------------------------------------------------------------------------
# Dataset source (verified against cricsheet.org/downloads/)
# --------------------------------------------------------------------------

# Cricsheet is the official, freely-redistributable source for ball-by-ball
# cricket data. This collection holds every men's Indian Premier League match.
CRICSHEET_IPL_URL = "https://cricsheet.org/downloads/ipl_male_json.zip"

# Advertised match count when this project was built. Validation reports drift
# rather than failing, because Cricsheet grows as new matches are played.
EXPECTED_MATCH_COUNT = 1243

# --------------------------------------------------------------------------
# Cricket domain constants
# --------------------------------------------------------------------------

# Standard T20 phase split used throughout the analysis.
PHASE_BOUNDARIES = {
    "Powerplay": (1, 6),
    "Middle": (7, 15),
    "Death": (16, 20),
}

# A T20 innings has 20 overs; anything beyond this is a super over.
REGULATION_OVERS = 20

# Dismissal kinds credited to the bowler.
BOWLER_WICKET_KINDS = frozenset(
    {
        "bowled",
        "caught",
        "lbw",
        "stumped",
        "hit wicket",
        "caught and bowled",
    }
)

# Dismissal kinds that do NOT count against a batter's batting average.
NON_DISMISSAL_KINDS = frozenset({"retired hurt", "retired not out"})

# --------------------------------------------------------------------------
# Database
# --------------------------------------------------------------------------

load_dotenv(PROJECT_ROOT / ".env", override=True)

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", "3306")),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", ""),
    "database": os.getenv("DB_NAME", "cricket_analytics"),
}


def sqlalchemy_url(include_database: bool = True) -> str:
    """Build a SQLAlchemy connection URL for the configured MySQL server.

    PyMySQL is used because it is pure Python and therefore installs on Windows
    without a C compiler, keeping the project reproducible.
    """
    config = DB_CONFIG
    credentials = f"{config['user']}:{config['password']}"
    location = f"{config['host']}:{config['port']}"
    database = config["database"] if include_database else ""
    return f"mysql+pymysql://{credentials}@{location}/{database}"
