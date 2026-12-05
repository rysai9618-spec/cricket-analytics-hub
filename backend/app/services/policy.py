"""Approved publication definitions; disputed and advanced metrics stay withheld."""
from ..schemas import KnownIssue, MetricDefinition, Methodology, Metric, Sample

ISSUES = (
    ("M01", "Legacy tie-excluding win rates retain tied wins in the numerator.",
     ("team.win_pct_excl_ties",)),
    ("M02", "Legacy season and role win rates use inconsistent no-result denominators.",
     ("team.season_win_pct", "team.role_win_pct")),
    ("M03", "Legacy phase-contribution strike rates have missing identity joins.",
     ("batting.powerplay_strike_rate", "batting.middle_strike_rate", "batting.death_strike_rate")),
    ("M04", "Legacy Python and SQL venue indices use different reference and assignment methods.",
     ("venue.venue_index", "venue.classification")),
)
BLOCKED_METRICS = frozenset(metric for _, _, metrics in ISSUES for metric in metrics)
CORE_DEFINITION_VERSION = "core-regulation-v1"
EXPLORER_DEFINITION_VERSION = "explorers-regulation-v1"
SCORECARD_DEFINITION_VERSION = "match-scorecard-v1"
RELEASED_METRICS = frozenset(
    [f"batting.{name}" for name in ("matches_played", "innings", "runs", "balls_faced", "dismissals", "fours", "sixes", "average", "strike_rate", "boundary_run_pct", "batter_dot_pct")]
    + [f"bowling.{name}" for name in ("matches_played", "innings", "legal_balls", "runs_conceded", "wickets", "economy", "average", "strike_rate", "team_scoreless_dot_pct")]
    + [f"overview.{name}" for name in ("matches", "players_in_squads", "venues", "regulation_runs", "pooled_run_rate")]
    + [f"phase.{name}" for name in ("runs", "legal_balls", "bowler_wickets", "batter_dismissals", "run_rate")]
    + [f"team.{name}" for name in ("matches", "wins", "losses", "ties", "no_results", "unresolved_ties", "decided_matches", "regulation_runs", "legal_balls", "pooled_run_rate")]
    + [f"venue.{name}" for name in ("matches", "average_first_innings_score", "pooled_run_rate")]
    + [f"match.{name}" for name in ("innings_runs", "team_wickets", "legal_balls")]
)


def withheld(metric_id: str, sample: Sample, unit: str = "percent", *,
             reason_code="METRIC_NOT_VERIFIED") -> Metric[float]:
    # Explicitly withheld metrics cannot be released through this helper.
    return Metric[float](metric_id=metric_id, value=None, unit=unit,
        status="withheld", reason_code=reason_code, sample=sample,
        definition_version="phase1-proposal-unreleased")


def methodology() -> Methodology:
    definitions = []
    candidates = [
        ("team.win_pct", "Final-outcome win percentage", "percent", "100 * W / (N - A - U)", "matches", 10, []),
        ("team.win_pct_excl_ties", "Win percentage excluding ties", "percent", "100 * (W - WT) / (N - A - T)", "matches", 10, ["M01"]),
        ("team.season_win_pct", "Season win percentage", "percent", "100 * season wins / season decided matches", "matches", 10, ["M02"]),
        ("team.role_win_pct", "Role win percentage", "percent", "100 * role wins / role decided matches", "matches", 10, ["M02"]),
        ("batting.average", "Batting average", "runs_per_dismissal", "runs_off_bat / batter_dismissals", "dismissals", 30, []),
        ("batting.strike_rate", "Batting strike rate", "runs_per_100_balls_faced", "100 * runs_off_bat / balls_faced", "balls_faced", 500, []),
        ("bowling.economy", "Bowling economy", "runs_per_over", "6 * bowler_runs_conceded / legal_balls", "legal_balls", 500, []),
        ("bowling.average", "Bowling average", "runs_per_wicket", "bowler_runs_conceded / bowler_wickets", "wickets", 30, []),
        ("bowling.strike_rate", "Bowling strike rate", "balls_per_wicket", "legal_balls / bowler_wickets", "wickets", 30, []),
        ("venue.venue_index", "Venue index (candidate)", "relative_index", "0.6 * relative_first_innings_score + 0.4 * relative_pooled_run_rate", "matches", 10, ["M04"]),
        ("venue.classification", "Venue classification (candidate)", "classification", "Reference-index terciles; tied boundaries balanced; reference population >= 3 eligible venues", "matches", 10, ["M04"]),
    ]
    for phase in ("powerplay", "middle", "death"):
        candidates.append((f"batting.{phase}_strike_rate", f"{phase.title()} strike rate",
            "runs_per_100_balls_faced", "100 * phase runs / phase balls faced", "balls_faced", 300, ["M03"]))
    existing = {candidate[0] for candidate in candidates}
    formulas = {
        "matches_played": "COUNT(DISTINCT selected squad match_id)",
        "innings": "COUNT(DISTINCT recorded match_id, innings_no appearances)",
        "runs": "SUM(runs_off_bat) for batting; SUM(runs_total) for phases",
        "balls_faced": "SUM(is_ball_faced); project convention includes no-balls, excludes wides",
        "dismissals": "SUM(is_batter_dismissal) attributed to player_out_id",
        "fours": "SUM(is_boundary_4)", "sixes": "SUM(is_boundary_6)",
        "boundary_run_pct": "100 * (4*fours + 6*sixes) / runs_off_bat",
        "batter_dot_pct": "100 * faced balls with zero runs_off_bat / balls_faced",
        "legal_balls": "SUM(is_legal_delivery); wides and no-balls excluded",
        "runs_conceded": "SUM(bowler_runs); runs_off_bat + wides + no-balls",
        "wickets": "SUM(is_bowler_wicket); excludes run outs and non-dismissals",
        "team_scoreless_dot_pct": "100 * legal deliveries with zero total team runs / legal_balls",
        "matches": "COUNT(DISTINCT selected match_id)",
        "players_in_squads": "COUNT(DISTINCT selected squad player_id)",
        "venues": "COUNT(DISTINCT selected venue_id)",
        "regulation_runs": "SUM(runs_total) in selected regulation innings",
        "pooled_run_rate": "6 * SUM(runs_total) / SUM(is_legal_delivery)",
        "bowler_wickets": "SUM(is_bowler_wicket)",
        "batter_dismissals": "SUM(is_batter_dismissal)",
        "run_rate": "6 * SUM(runs_total) / SUM(is_legal_delivery)",
        "wins": "COUNT(selected fixtures with focal team as recorded final winner)",
        "losses": "COUNT(selected fixtures with the opposing team as recorded final winner)",
        "ties": "COUNT(selected regulation ties, including resolved ties)",
        "no_results": "COUNT(selected no-result fixtures)",
        "unresolved_ties": "COUNT(selected ties without a recorded winner)",
        "decided_matches": "wins + losses; excludes no-results and unresolved ties",
        "average_first_innings_score": "SUM(recorded first regulation innings totals) / COUNT(those innings)",
        "innings_runs": "SUM(recorded innings runs_total), with super overs separated",
        "team_wickets": "SUM(is_batter_dismissal) across the innings; excludes retired hurt/not out",
    }
    for metric_id in sorted(RELEASED_METRICS - existing):
        namespace, name = metric_id.split(".")
        sample_unit, minimum = "matches", 0
        if namespace == "batting" and name in {"boundary_run_pct", "batter_dot_pct"}:
            sample_unit, minimum = "balls_faced", 500
        if namespace == "bowling" and name == "team_scoreless_dot_pct":
            sample_unit, minimum = "legal_balls", 500
        if namespace == "venue" and name != "matches":
            minimum = 10
        unit = ("percent" if name.endswith("_pct") else "runs_per_over" if name in {"pooled_run_rate", "run_rate"}
                else "runs" if name in {"regulation_runs", "innings_runs", "average_first_innings_score"} else "count")
        if namespace == "phase":
            unit = {"runs": "runs", "legal_balls": "balls", "bowler_wickets": "wickets",
                    "batter_dismissals": "dismissals", "run_rate": "runs_per_over"}[name]
        elif namespace in {"team", "match"} and name == "legal_balls":
            unit = "balls"
        elif metric_id == "match.team_wickets":
            unit = "dismissals"
        formula = formulas[name]
        if name == "runs":
            formula = "SUM(runs_total) within the selected regulation phase" if namespace == "phase" else "SUM(runs_off_bat)"
        if name == "innings":
            formula = ("COUNT(DISTINCT match_id, innings_no with a recorded bowling appearance)" if namespace == "bowling" else
                       "COUNT(DISTINCT match_id, innings_no with striker, non-striker or dismissed-player appearance)")
        candidates.append((metric_id, metric_id.replace("_", " "), unit, formula, sample_unit, minimum, []))
    candidates.extend([
        ("venue.chasing_win_pct", "Venue chasing win percentage", "percent", "Not released in this phase", "matches", 10, []),
        ("batting.consistency_score", "Consistency (candidate)", "relative_index", "Not implemented or released", "innings", 10, []),
        ("batting.run_contribution_pct", "Run contribution (candidate)", "percent", "Not implemented or released", "matches", 0, []),
    ])
    for metric_id, label, unit, formula, sample_unit, minimum, issues in candidates:
        verified = metric_id in RELEASED_METRICS and not issues
        version = (SCORECARD_DEFINITION_VERSION if metric_id.startswith("match.") else
                   EXPLORER_DEFINITION_VERSION if metric_id.startswith(("team.", "venue.")) else CORE_DEFINITION_VERSION)
        definitions.append(MetricDefinition(metric_id=metric_id, label=label, unit=unit,
            formula=formula, population=("Recorded innings scorecard; super overs separated; positive denominators, no career minima. "
                if metric_id.startswith("match.") else "Selected regulation population; no-result scoring retained; super overs excluded. ")
                + "Batting phase strike rates remain withheld; other phase batting rates use 300 faced balls. "
                + "Single-match batting/bowling scorecards use match-scorecard-v1 and positive denominators, not career minima. "
                + "Within venue profiles, phase scoring rates use explorers-regulation-v1 and require ten selected matches. "
                + "Verification describes this implementation, not full database reconciliation. See docs/metric-policy.md.",
            minimum_samples=[{"unit": sample_unit, "minimum": minimum}] if minimum else [],
            release_status="verified" if verified else "withheld" if issues or metric_id.startswith(("team.", "venue.")) else "proposed", issue_ids=issues,
            definition_version=version if verified else "phase1-proposal-unreleased"))
    return Methodology(definitions=definitions, issues=[KnownIssue(issue_id=key,
        summary=description, affected_metric_ids=list(metrics)) for key, description, metrics in ISSUES])
