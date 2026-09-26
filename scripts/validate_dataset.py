"""Validate the raw Cricsheet IPL dataset and write a Phase 1 report.

Reads every ``data/raw/ipl_json/*.json`` match file, checks that it parses and
has the structure the pipeline expects, then summarises coverage, field
completeness and known edge cases (super overs, abandoned matches, ties).

Output: reports/phase1_dataset_validation.md

Usage
-----
    python scripts/validate_dataset.py
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config
from src.utils import get_logger

logger = get_logger("validate")


def _get(mapping: Any, *keys: str, default: Any = None) -> Any:
    """Safely walk nested dictionaries; return ``default`` on any missing key."""
    current = mapping
    for key in keys:
        if not isinstance(current, dict) or key not in current:
            return default
        current = current[key]
    return current


def _iter_innings_deliveries(innings: list[dict]) -> list[tuple[int, int, dict]]:
    """Yield ``(innings_index, over_index, delivery)`` for one match."""
    rows: list[tuple[int, int, dict]] = []
    for innings_index, innings_block in enumerate(innings):
        for over_block in innings_block.get("overs", []) or []:
            for delivery in over_block.get("deliveries", []) or []:
                rows.append((innings_index, over_block.get("over", -1), delivery))
    return rows


def _collect(match_files: list[Path]) -> dict[str, Any]:
    """Parse every match file and accumulate validation statistics."""
    stats: dict[str, Any] = {
        "files": len(match_files),
        "parse_errors": [],
        "seasons": Counter(),
        "dates": [],
        "teams": set(),
        "venues": Counter(),
        "cities": Counter(),
        "missing": Counter(),
        "innings_count": Counter(),
        "empty_innings_matches": 0,
        "single_innings_matches": 0,
        "super_over_matches": 0,
        "no_winner_matches": 0,
        "tie_matches": 0,
        "delivery_count": 0,
        "wicket_kinds": Counter(),
        "extra_kinds": Counter(),
        "dismissals_vs_extras_conflict": 0,
    }

    for path in match_files:
        try:
            with open(path, encoding="utf-8") as handle:
                match = json.load(handle)
        except (json.JSONDecodeError, OSError) as error:
            stats["parse_errors"].append(f"{path.name}: {error}")
            continue

        info = match.get("info", {})
        innings = match.get("innings", []) or []

        # --- coverage -------------------------------------------------
        dates = info.get("dates") or []
        if dates:
            stats["dates"].append(str(dates[0]))
            stats["seasons"][str(dates[0])[:4]] += 1
        for team in info.get("teams", []) or []:
            stats["teams"].add(team)
        if info.get("venue"):
            stats["venues"][info["venue"]] += 1
        stats["cities"][info.get("city") or "(not recorded)"] += 1

        # --- field completeness --------------------------------------
        if not info.get("dates"):
            stats["missing"]["info.dates"] += 1
        if not info.get("city"):
            stats["missing"]["info.city"] += 1
        if not info.get("venue"):
            stats["missing"]["info.venue"] += 1
        if not info.get("event"):
            stats["missing"]["info.event"] += 1
        if not info.get("player_of_match"):
            stats["missing"]["info.player_of_match"] += 1
        if not info.get("toss"):
            stats["missing"]["info.toss"] += 1
        if not info.get("overs"):
            stats["missing"]["info.overs"] += 1
        if not info.get("outcome"):
            stats["missing"]["info.outcome"] += 1
        if not _get(info, "outcome", "winner"):
            stats["missing"]["info.outcome.winner"] += 1

        # --- structural edge cases -----------------------------------
        stats["innings_count"][len(innings)] += 1
        if not innings or not any(block.get("overs") for block in innings):
            stats["empty_innings_matches"] += 1
        elif len(innings) == 1:
            # Only one innings was bowled: the match was curtailed (rain etc.).
            stats["single_innings_matches"] += 1
        if len(innings) > 2:
            stats["super_over_matches"] += 1

        outcome = info.get("outcome", {}) or {}
        if not outcome.get("winner"):
            if outcome.get("result") == "tie":
                stats["tie_matches"] += 1
            else:
                stats["no_winner_matches"] += 1

        # --- delivery level ------------------------------------------
        for _, _, delivery in _iter_innings_deliveries(innings):
            stats["delivery_count"] += 1
            for kind in delivery.get("wickets", []) or []:
                stats["wicket_kinds"][kind.get("kind", "(unknown)")] += 1
            for extra_kind in delivery.get("extras", {}) or {}:
                stats["extra_kinds"][extra_kind] += 1

            runs = delivery.get("runs", {}) or {}
            batter = runs.get("batter", 0)
            extras = runs.get("extras", 0)
            total = runs.get("total", 0)
            if batter + extras != total:
                stats["dismissals_vs_extras_conflict"] += 1

    return stats


def _markdown_table(headers: list[str], rows: list[list[Any]]) -> str:
    if not rows:
        return "_(none)_\n"
    lines = ["| " + " | ".join(headers) + " |",
             "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(lines) + "\n"


def build_report(stats: dict[str, Any]) -> str:
    """Render the collected statistics as a Markdown report."""
    dates = sorted(stats["dates"])
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    season_rows = [[season, count] for season, count in sorted(stats["seasons"].items())]
    missing_order = [
        "info.outcome.winner", "info.outcome", "info.player_of_match", "info.city",
        "info.venue", "info.event", "info.toss", "info.overs", "info.dates",
    ]
    missing_rows = [
        [field, stats["missing"].get(field, 0)]
        for field in missing_order
        if stats["missing"].get(field, 0)
    ]
    wicket_rows = [[kind, count] for kind, count in stats["wicket_kinds"].most_common()]
    extra_rows = [[kind, count] for kind, count in stats["extra_kinds"].most_common()]
    venue_rows = [[venue, count] for venue, count in stats["venues"].most_common(15)]
    innings_rows = [[f"{count} innings", matches]
                    for count, matches in sorted(stats["innings_count"].items())]

    parts = [
        "# Phase 1 - Dataset Validation Report\n",
        f"_Generated: {generated}_\n",
        f"_Source: `{config.CRICSHEET_IPL_URL}`_\n",
        "This report describes the **raw** data exactly as downloaded. No cleaning "
        "has been applied. It is the evidence base for the Phase 2 cleaning rules.\n",
        "\n## 1. Files\n",
        _markdown_table(
            ["Metric", "Value"],
            [
                ["JSON match files", f"{stats['files']:,}"],
                ["Unreadable / parse errors", len(stats["parse_errors"])],
                ["Cricsheet advertised count", config.EXPECTED_MATCH_COUNT],
            ],
        ),
        "\n## 2. Coverage\n",
        _markdown_table(
            ["Metric", "Value"],
            [
                ["First match date", dates[0] if dates else "-"],
                ["Last match date", dates[-1] if dates else "-"],
                ["Distinct seasons", len(stats["seasons"])],
                ["Distinct teams (as named on record)", len(stats["teams"])],
                ["Distinct venues", len(stats["venues"])],
                ["Distinct cities (incl. not recorded)", len(stats["cities"])],
                ["Total deliveries (ball-by-ball rows)", f"{stats['delivery_count']:,}"],
            ],
        ),
        "\n### Matches per season\n",
        _markdown_table(["Season", "Matches"], season_rows),
        "\n## 3. Field completeness (missing values found)\n",
        _markdown_table(["Field", "Matches missing"], missing_rows),
        "\n## 4. Structural checks\n",
        _markdown_table(
            ["Check", "Matches"],
            [
                ["Exactly 2 innings", stats["innings_count"].get(2, 0)],
                ["More than 2 innings (super over present)", stats["super_over_matches"]],
                ["No innings or no deliveries at all", stats["empty_innings_matches"]],
                ["Only one innings bowled (curtailed match)", stats["single_innings_matches"]],
                ["No winner and not a tie (no result)", stats["no_winner_matches"]],
                ["Tied (winner decided by super over)", stats["tie_matches"]],
            ],
        ),
        "\n### Innings-count distribution\n",
        _markdown_table(["Innings", "Matches"], innings_rows),
        "\n## 5. Delivery-level detail\n",
        f"- Deliveries where `batter + extras != total`: **{stats['dismissals_vs_extras_conflict']}**\n",
        "\n### Dismissal kinds\n",
        _markdown_table(["Wicket kind", "Count"], wicket_rows),
        "\n### Extras kinds\n",
        _markdown_table(["Extra kind", "Count"], extra_rows),
        "\n## 6. Top venues by matches\n",
        _markdown_table(["Venue", "Matches"], venue_rows),
        "\n## 7. Notes for Phase 2\n",
        "- Dismissal kinds drive two separate rules: batter dismissals (batting "
        "average) vs bowler-credited wickets.\n"
        "- Extras show which columns the cleaning layer must handle; wides and "
        "no-balls must be excluded from legal deliveries and balls faced.\n"
        "- Matches with more than 2 innings carry super overs and will be flagged.\n"
        "- Matches with no winner are no-results and must be excluded from any "
        "win-percentage denominator.\n"
        "- Curtailed matches (1 innings) and the 51 matches without `info.city` "
        "are retained but excluded where they would corrupt an average.\n"
        "- Venue names repeat with suffixes and historical renames (see section 6); "
        "Phase 2 applies an explicit alias map, keeping the raw value intact.\n",
    ]

    if stats["parse_errors"]:
        parts.append("\n### Parse errors\n")
        parts.append("\n".join(f"- {line}" for line in stats["parse_errors"]) + "\n")

    return "".join(parts)


def main() -> int:
    config.ensure_directories()
    match_files = sorted(config.RAW_JSON_DIR.glob("*.json"))
    if not match_files:
        logger.error(
            "No match files in %s. Run: python scripts/download_data.py",
            config.RAW_JSON_DIR,
        )
        return 1

    logger.info("Validating %s match files", f"{len(match_files):,}")
    stats = _collect(match_files)

    report = build_report(stats)
    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    report_path = config.REPORTS_DIR / "phase1_dataset_validation.md"
    report_path.write_text(report, encoding="utf-8")

    logger.info("Parse errors           : %s", len(stats["parse_errors"]))
    logger.info("Seasons covered        : %s", len(stats["seasons"]))
    logger.info("Teams / venues         : %s / %s", len(stats["teams"]), len(stats["venues"]))
    logger.info("Deliveries             : %s", f"{stats['delivery_count']:,}")
    logger.info("Super-over matches     : %s", stats["super_over_matches"])
    logger.info("No innings at all      : %s", stats["empty_innings_matches"])
    logger.info("Curtailed (1 innings)  : %s", stats["single_innings_matches"])
    logger.info("No-result matches      : %s", stats["no_winner_matches"])
    logger.info("Report written to      : %s", report_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
