"""Shared helpers: logging, CSV IO, timing and chart styling.

Keeping these in one place avoids duplicate code across the pipeline modules.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Iterable

import pandas as pd

from src import config

_DEFAULT_LOG_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"
_LOGGER_NAME = "cricket_analytics"


def get_logger(name: str | None = None) -> logging.Logger:
    """Return a configured logger.

    Repeated calls do not stack handlers, so importing this in many modules is
    safe.
    """
    logger = logging.getLogger(_LOGGER_NAME if name is None else f"{_LOGGER_NAME}.{name}")
    if not logging.getLogger(_LOGGER_NAME).handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter(_DEFAULT_LOG_FORMAT))
        root = logging.getLogger(_LOGGER_NAME)
        root.addHandler(handler)
        root.setLevel(logging.INFO)
    return logger


def read_csv(path: Path, **kwargs) -> pd.DataFrame:
    """Read a CSV, failing loudly with a helpful message if it is missing."""
    if not path.exists():
        raise FileNotFoundError(
            f"Expected data file not found: {path}. "
            "Run the pipeline first (see scripts/run_pipeline.py)."
        )
    # low_memory=False avoids pandas inferring different dtypes per chunk, which
    # otherwise warns on sparse columns such as fielder_2.
    kwargs.setdefault("low_memory", False)
    return pd.read_csv(path, **kwargs)


def write_csv(df: pd.DataFrame, path: Path, index: bool = False) -> Path:
    """Write a DataFrame to CSV, creating the parent directory if needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=index)
    return path


def log_dataframe_summary(df: pd.DataFrame, label: str, logger: logging.Logger | None = None) -> None:
    """Log row/column counts plus a compact missing-value summary."""
    logger = logger or get_logger()
    missing = df.isna().sum()
    missing = missing[missing > 0].sort_values(ascending=False)
    logger.info("%s | rows=%s cols=%s", label, f"{len(df):,}", df.shape[1])
    if missing.empty:
        logger.info("%s | no missing values", label)
    else:
        for column, count in missing.items():
            pct = count / len(df) * 100 if len(df) else 0.0
            logger.info("%s | missing %s: %s (%.2f%%)", label, column, f"{count:,}", pct)


def describe_columns(df: pd.DataFrame, columns: Iterable[str]) -> pd.DataFrame:
    """Return a small profile table for the given columns."""
    columns = [c for c in columns if c in df.columns]
    profile = pd.DataFrame(
        {
            "dtype": df[columns].dtypes.astype(str),
            "non_null": df[columns].notna().sum(),
            "null": df[columns].isna().sum(),
            "unique": df[columns].nunique(dropna=True),
        }
    )
    profile.index.name = "column"
    return profile


def set_chart_style(headless: bool = True) -> None:
    """Apply one consistent, readable Matplotlib style to every chart.

    ``headless=True`` (the default) is used by scripts, which write charts to
    files. Notebooks pass ``headless=False`` so they keep the inline backend and
    can display figures as well as save them.
    """
    import matplotlib

    if headless:
        matplotlib.use("Agg")  # charts are written to files, never shown
    import matplotlib.pyplot as plt
    import seaborn as sns

    sns.set_theme(style="whitegrid", context="talk")
    plt.rcParams.update(
        {
            "figure.dpi": 110,
            "savefig.dpi": 150,
            "savefig.bbox": "tight",
            "axes.titlesize": 16,
            "axes.titleweight": "bold",
            "axes.labelsize": 12,
            "axes.labelweight": "normal",
            "legend.frameon": False,
            "figure.autolayout": False,
        }
    )


def save_figure(fig, filename: str, logger: logging.Logger | None = None,
                close: bool = True) -> Path:
    """Save a Matplotlib figure into visualizations/.

    ``close=False`` leaves the figure open so a notebook can display it inline
    after saving.
    """
    import matplotlib.pyplot as plt

    logger = logger or get_logger()
    config.VISUALIZATIONS_DIR.mkdir(parents=True, exist_ok=True)
    path = config.VISUALIZATIONS_DIR / filename
    fig.savefig(path)
    if close:
        plt.close(fig)
    logger.info("Saved chart: %s", path.name)
    return path
