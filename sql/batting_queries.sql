-- ===========================================================================
-- Cricket Analytics Hub - batting queries
-- ===========================================================================
-- Read-only analytical queries over the batting outputs. Each query is tagged
-- with a "-- name: <slug>" comment so scripts/run_queries.py can execute it and
-- save the result set to data/output/sql/batting_queries/<slug>.csv.
--
-- Conventions (see reports/metric_definitions.md):
--   * super-over innings are excluded everywhere (is_super_over = 0)
--   * a batter's "innings" includes appearances where they faced no ball
--   * runs are runs off the bat; strike rate = runs / balls faced * 100
-- ===========================================================================


-- ---------------------------------------------------------------------------
-- Basic
-- ---------------------------------------------------------------------------

-- name: top_run_scorers
-- question: The leading run scorers, with average and strike rate alongside.
SELECT player_name,
       matches,
       innings,
       not_outs,
       runs,
       average,
       strike_rate
FROM agg_batting_summary
ORDER BY runs DESC
LIMIT 20;


-- name: best_strike_rates
-- question: Who scores fastest, among batters with a real sample?
-- note: 500 balls faced is roughly two seasons of exposure.
SELECT player_name, innings, runs, balls_faced, strike_rate
FROM agg_batting_summary
WHERE balls_faced >= 500
ORDER BY strike_rate DESC
LIMIT 20;


-- name: best_batting_averages
-- question: Who is hardest to dismiss, among batters dismissed 30+ times?
-- note: dividing by dismissals (not innings) is what credits not-out innings.
SELECT player_name, innings, not_outs, runs, dismissals, average
FROM agg_batting_summary
WHERE dismissals >= 30
ORDER BY average DESC
LIMIT 20;


-- name: boundary_leaders
-- question: Who hits the most fours and sixes combined?
SELECT player_name, runs, fours, sixes, (fours + sixes) AS total_boundaries
FROM agg_batting_summary
ORDER BY total_boundaries DESC
LIMIT 20;


-- name: milestone_leaders
-- question: Who has the most fifties and hundreds?
SELECT player_name, innings, fifties, hundreds, highest_score
FROM agg_batting_summary
ORDER BY hundreds DESC, fifties DESC
LIMIT 20;


-- ---------------------------------------------------------------------------
-- Intermediate
-- ---------------------------------------------------------------------------

-- name: boundary_dependency_pct
-- question: How much of each big scorer's output arrives in boundaries?
-- formula: (fours * 4 + sixes * 6) / runs * 100
SELECT player_name,
       runs,
       fours,
       sixes,
       ROUND((fours * 4 + sixes * 6) / NULLIF(runs, 0) * 100, 2) AS boundary_pct
FROM agg_batting_summary
WHERE runs >= 1000
ORDER BY boundary_pct DESC
LIMIT 20;


-- name: season_top_run_scorers
-- question: Who topped the run charts in each season?
-- technique: ROW_NUMBER ranks batters within each season.
WITH season_runs AS (
    SELECT m.season,
           d.batter_id,
           SUM(d.runs_off_bat) AS runs
    FROM fact_deliveries d
    JOIN fact_matches m ON m.match_id = d.match_id
    WHERE d.is_super_over = 0
    GROUP BY m.season, d.batter_id
),
ranked AS (
    SELECT season,
           batter_id,
           runs,
           ROW_NUMBER() OVER (PARTITION BY season ORDER BY runs DESC) AS rank_in_season
    FROM season_runs
)
SELECT r.season, p.player_name, r.runs
FROM ranked r
JOIN dim_players p ON p.player_id = r.batter_id
WHERE r.rank_in_season = 1
ORDER BY r.season;


-- name: phase_strike_rates_leaders
-- question: Who strikes fastest in each phase (minimum 300 balls in that phase)?
-- technique: one ranking per phase, then the top five of each.
WITH phase_batting AS (
    SELECT d.batter_id,
           d.phase,
           d.phase_order,
           SUM(d.runs_off_bat)  AS runs,
           SUM(d.is_ball_faced) AS balls_faced
    FROM fact_deliveries d
    WHERE d.is_super_over = 0
    GROUP BY d.batter_id, d.phase, d.phase_order
),
qualified AS (
    SELECT batter_id,
           phase,
           phase_order,
           runs,
           balls_faced,
           ROUND(runs / NULLIF(balls_faced, 0) * 100, 2) AS strike_rate
    FROM phase_batting
    WHERE balls_faced >= 300
),
ranked AS (
    SELECT qualified.*,
           ROW_NUMBER() OVER (PARTITION BY phase ORDER BY strike_rate DESC) AS rn
    FROM qualified
)
SELECT r.phase, r.phase_order, p.player_name, r.runs, r.balls_faced, r.strike_rate
FROM ranked r
JOIN dim_players p ON p.player_id = r.batter_id
WHERE r.rn <= 5
ORDER BY r.phase_order, r.strike_rate DESC;
