-- ===========================================================================
-- Cricket Analytics Hub - bowling queries
-- ===========================================================================
-- Read-only analytical queries over the bowling outputs. Tagged with
-- "-- name: <slug>" for scripts/run_queries.py (results saved to
-- data/output/sql/bowling_queries/<slug>.csv).
--
-- Conventions (see reports/metric_definitions.md):
--   * wickets are bowler-credited: run outs, retired and obstruction excluded
--   * runs conceded = runs off bat + wides + no-balls (byes/leg-byes excluded)
--   * economy = runs conceded / legal balls * 6
--   * super-over innings are excluded everywhere
-- ===========================================================================


-- ---------------------------------------------------------------------------
-- Basic
-- ---------------------------------------------------------------------------

-- name: top_wicket_takers
-- question: The leading wicket takers, with economy and average alongside.
SELECT player_name, matches, innings, balls, runs_conceded, wickets, economy, average, strike_rate
FROM agg_bowling_summary
ORDER BY wickets DESC
LIMIT 20;


-- name: best_economy_rates
-- question: Who concedes the fewest runs per over, among 500+ legal balls?
SELECT player_name, innings, balls, runs_conceded, wickets, economy
FROM agg_bowling_summary
WHERE balls >= 500
ORDER BY economy ASC
LIMIT 20;


-- name: best_bowling_averages
-- question: Who takes wickets most cheaply, among 30+ wickets?
SELECT player_name, wickets, runs_conceded, average
FROM agg_bowling_summary
WHERE wickets >= 30
ORDER BY average ASC
LIMIT 20;


-- name: best_bowling_strike_rates
-- question: Who takes a wicket most often (fewest balls per wicket)?
SELECT player_name, wickets, balls, strike_rate
FROM agg_bowling_summary
WHERE wickets >= 30
ORDER BY strike_rate ASC
LIMIT 20;


-- name: wicket_haul_leaders
-- question: Who has the most four- and five-wicket hauls?
-- note: best_bowling_* are the best single-innings figures (wickets, then runs).
SELECT player_name,
       innings,
       wickets,
       four_wicket_hauls,
       five_wicket_hauls,
       (four_wicket_hauls + five_wicket_hauls) AS haul_matches,
       best_bowling_wickets,
       best_bowling_runs
FROM agg_bowling_summary
ORDER BY five_wicket_hauls DESC, four_wicket_hauls DESC
LIMIT 20;


-- ---------------------------------------------------------------------------
-- Intermediate
-- ---------------------------------------------------------------------------

-- name: dot_ball_specialists
-- question: Who bowls the highest share of dot balls, among 500+ balls?
-- formula: dot_pct = dot_balls / legal balls * 100
SELECT player_name,
       balls,
       dot_balls,
       ROUND(dot_balls / NULLIF(balls, 0) * 100, 2) AS dot_pct,
       economy
FROM agg_bowling_summary
WHERE balls >= 500
ORDER BY dot_pct DESC
LIMIT 20;


-- name: best_bowling_figures_innings
-- question: The best single-innings figures in IPL history.
-- technique: aggregate per (match, innings, bowler), then rank wickets then runs.
WITH innings_figures AS (
    SELECT d.match_id,
           d.innings_no,
           d.bowler_id,
           d.bowling_team_id,
           SUM(d.is_bowler_wicket) AS wickets,
           SUM(d.bowler_runs)      AS runs_conceded
    FROM fact_deliveries d
    WHERE d.is_super_over = 0
    GROUP BY d.match_id, d.innings_no, d.bowler_id, d.bowling_team_id
)
SELECT p.player_name,
       m.season,
       f.match_id,
       t.team_name AS team,
       v.venue_name,
       f.wickets,
       f.runs_conceded
FROM innings_figures f
JOIN dim_players p ON p.player_id = f.bowler_id
JOIN fact_matches m ON m.match_id = f.match_id
JOIN dim_teams t ON t.team_id = f.bowling_team_id
JOIN dim_venues v ON v.venue_id = m.venue_id
ORDER BY f.wickets DESC, f.runs_conceded ASC
LIMIT 20;


-- name: phase_economy_leaders
-- question: Who is the most economical bowler in each phase (minimum 500 balls)?
-- technique: rank within each phase, keep the top five.
WITH phase_bowling AS (
    SELECT d.bowler_id,
           d.phase,
           d.phase_order,
           SUM(d.is_legal_delivery) AS balls,
           SUM(d.bowler_runs)       AS runs_conceded,
           SUM(d.is_bowler_wicket)  AS wickets
    FROM fact_deliveries d
    WHERE d.is_super_over = 0
    GROUP BY d.bowler_id, d.phase, d.phase_order
),
qualified AS (
    SELECT *,
           ROUND(runs_conceded / NULLIF(balls, 0) * 6, 2) AS economy
    FROM phase_bowling
    WHERE balls >= 500
),
ranked AS (
    SELECT qualified.*,
           ROW_NUMBER() OVER (PARTITION BY phase ORDER BY economy ASC) AS rn
    FROM qualified
)
SELECT r.phase, r.phase_order, p.player_name, r.balls, r.runs_conceded, r.wickets, r.economy
FROM ranked r
JOIN dim_players p ON p.player_id = r.bowler_id
WHERE r.rn <= 5
ORDER BY r.phase_order, r.economy;


-- name: maidens_derived
-- question: Which bowlers have bowled the most maidens?
-- formula: a maiden is a complete over (6 legal balls) conceding 0 runs.
-- note: Cricsheet does not supply maidens, so they are derived here.
WITH over_stats AS (
    SELECT d.bowler_id,
           d.match_id,
           d.innings_no,
           d.over_no,
           SUM(d.is_legal_delivery) AS legal,
           SUM(d.bowler_runs)       AS conceded
    FROM fact_deliveries d
    WHERE d.is_super_over = 0
    GROUP BY d.bowler_id, d.match_id, d.innings_no, d.over_no
)
SELECT p.player_name, COUNT(*) AS maidens
FROM over_stats o
JOIN dim_players p ON p.player_id = o.bowler_id
WHERE o.legal = 6 AND o.conceded = 0
GROUP BY p.player_id, p.player_name
ORDER BY maidens DESC
LIMIT 20;
