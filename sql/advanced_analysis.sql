-- ===========================================================================
-- Cricket Analytics Hub - advanced analysis
-- ===========================================================================
-- Read-only queries that go beyond simple leaderboards: consistency, workload
-- share, team dependency, situational splits, trends and head-to-head records.
-- Tagged with "-- name: <slug>" for scripts/run_queries.py (results saved to
-- data/output/sql/advanced_analysis/<slug>.csv).
--
-- No invented composite scores: every column here is a defined, documented
-- metric from reports/metric_definitions.md, or a raw count.
-- ===========================================================================


-- name: consistency_scores
-- question: Who scores most reliably, beyond their average?
-- formula: consistency = GREATEST(0, 1 - stddev(innings runs) / mean(innings runs))
-- note: STDDEV_SAMP matches the sample standard deviation used by the Python
--       pipeline; only players with 10+ innings are shown.
WITH appearances AS (
    SELECT match_id, innings_no, batter_id AS player_id
    FROM fact_deliveries WHERE is_super_over = 0
    UNION
    SELECT match_id, innings_no, non_striker_id
    FROM fact_deliveries WHERE is_super_over = 0 AND non_striker_id IS NOT NULL
    UNION
    SELECT match_id, innings_no, player_out_id
    FROM fact_deliveries WHERE is_super_over = 0 AND player_out_id IS NOT NULL
),
innings_runs AS (
    SELECT match_id, innings_no, batter_id AS player_id, SUM(runs_off_bat) AS runs
    FROM fact_deliveries
    WHERE is_super_over = 0
    GROUP BY match_id, innings_no, batter_id
)
SELECT p.player_name,
       COUNT(*)                                                         AS innings,
       ROUND(AVG(COALESCE(ir.runs, 0)), 2)                              AS mean_runs,
       ROUND(STDDEV_SAMP(COALESCE(ir.runs, 0)), 2)                      AS sd_runs,
       ROUND(GREATEST(0, 1 - STDDEV_SAMP(COALESCE(ir.runs, 0))
                              / NULLIF(AVG(COALESCE(ir.runs, 0)), 0)), 3) AS consistency_score
FROM appearances a
LEFT JOIN innings_runs ir
       ON ir.match_id = a.match_id
      AND ir.innings_no = a.innings_no
      AND ir.player_id = a.player_id
JOIN dim_players p ON p.player_id = a.player_id
GROUP BY p.player_id, p.player_name
HAVING COUNT(*) >= 10
ORDER BY consistency_score DESC
LIMIT 20;


-- name: run_contribution_pct
-- question: How large a share of their team's runs does each player account for?
-- formula: player runs / team runs in matches the player was in the XI * 100
-- note: the denominator uses the team's runs in the matches the player was
--       actually selected for (fact_squads), not the team's whole history.
--       A 20-match floor keeps short cameos out of the leaderboard.
WITH team_runs AS (
    SELECT match_id, batting_team_id AS team_id, SUM(runs_total) AS runs
    FROM fact_deliveries
    WHERE is_super_over = 0
    GROUP BY match_id, batting_team_id
),
player_runs AS (
    SELECT batter_id AS player_id, SUM(runs_off_bat) AS runs
    FROM fact_deliveries
    WHERE is_super_over = 0
    GROUP BY batter_id
)
SELECT p.player_name,
       pr.runs                                        AS player_runs,
       SUM(tr.runs)                                   AS team_runs_while_playing,
       COUNT(*)                                       AS matches_in_xi,
       ROUND(pr.runs / SUM(tr.runs) * 100, 2)         AS run_contribution_pct
FROM fact_squads s
JOIN team_runs tr ON tr.match_id = s.match_id AND tr.team_id = s.team_id
JOIN player_runs pr ON pr.player_id = s.player_id
JOIN dim_players p ON p.player_id = s.player_id
GROUP BY p.player_id, p.player_name, pr.runs
HAVING COUNT(*) >= 20
ORDER BY run_contribution_pct DESC
LIMIT 20;


-- name: team_dependency
-- question: How much does each team rely on its single leading scorer?
-- formula: top scorer's runs / team total runs * 100
WITH player_team_runs AS (
    SELECT batting_team_id AS team_id, batter_id AS player_id, SUM(runs_off_bat) AS runs
    FROM fact_deliveries
    WHERE is_super_over = 0
    GROUP BY batting_team_id, batter_id
),
team_total AS (
    SELECT team_id, SUM(runs) AS runs
    FROM player_team_runs
    GROUP BY team_id
),
ranked AS (
    SELECT player_team_runs.*,
           ROW_NUMBER() OVER (PARTITION BY team_id ORDER BY runs DESC) AS rn
    FROM player_team_runs
)
SELECT t.team_name,
       p.player_name                    AS top_scorer,
       r.runs                           AS top_scorer_runs,
       tt.runs                          AS team_runs,
       ROUND(r.runs / tt.runs * 100, 2) AS top_scorer_share_pct
FROM ranked r
JOIN team_total tt ON tt.team_id = r.team_id
JOIN dim_teams t ON t.team_id = r.team_id
JOIN dim_players p ON p.player_id = r.player_id
WHERE r.rn = 1
ORDER BY top_scorer_share_pct DESC;


-- name: chasing_vs_setting_splits
-- question: Which batters are better at chasing than at setting a total?
-- note: innings 1 = batting first, innings 2 = chasing; 1000+ balls to qualify.
WITH bat AS (
    SELECT d.batter_id,
           d.innings_no,
           SUM(d.runs_off_bat)  AS runs,
           SUM(d.is_ball_faced) AS balls
    FROM fact_deliveries d
    WHERE d.is_super_over = 0
      AND d.innings_no IN (1, 2)
    GROUP BY d.batter_id, d.innings_no
)
SELECT p.player_name,
       SUM(CASE WHEN bat.innings_no = 1 THEN bat.runs END)  AS batting_first_runs,
       ROUND(SUM(CASE WHEN bat.innings_no = 1 THEN bat.runs END)
             / NULLIF(SUM(CASE WHEN bat.innings_no = 1 THEN bat.balls END), 0) * 100, 2) AS batting_first_sr,
       SUM(CASE WHEN bat.innings_no = 2 THEN bat.runs END)  AS chasing_runs,
       ROUND(SUM(CASE WHEN bat.innings_no = 2 THEN bat.runs END)
             / NULLIF(SUM(CASE WHEN bat.innings_no = 2 THEN bat.balls END), 0) * 100, 2) AS chasing_sr
FROM bat
JOIN dim_players p ON p.player_id = bat.batter_id
GROUP BY p.player_id, p.player_name
HAVING SUM(bat.balls) >= 1000
ORDER BY chasing_sr DESC
LIMIT 20;


-- name: season_trends
-- question: How far has each long-career batter's strike rate moved?
-- note: first and last season only, so it reads as a direction, not a forecast.
WITH season_sr AS (
    SELECT m.season,
           d.batter_id,
           SUM(d.runs_off_bat)  AS runs,
           SUM(d.is_ball_faced) AS balls
    FROM fact_deliveries d
    JOIN fact_matches m ON m.match_id = d.match_id
    WHERE d.is_super_over = 0
    GROUP BY m.season, d.batter_id
),
ranked AS (
    SELECT season_sr.*,
           ROW_NUMBER() OVER (PARTITION BY batter_id ORDER BY season ASC)  AS rn_asc,
           ROW_NUMBER() OVER (PARTITION BY batter_id ORDER BY season DESC) AS rn_desc,
           COUNT(*) OVER (PARTITION BY batter_id)                          AS seasons
    FROM season_sr
),
first_last AS (
    SELECT a.batter_id,
           a.season                                              AS first_season,
           ROUND(a.runs / NULLIF(a.balls, 0) * 100, 2)           AS first_sr,
           b.season                                              AS last_season,
           ROUND(b.runs / NULLIF(b.balls, 0) * 100, 2)           AS last_sr,
           a.seasons
    FROM ranked a
    JOIN ranked b ON b.batter_id = a.batter_id AND b.rn_desc = 1
    WHERE a.rn_asc = 1
)
SELECT p.player_name,
       fl.seasons,
       fl.first_season,
       fl.first_sr,
       fl.last_season,
       fl.last_sr,
       ROUND(fl.last_sr - fl.first_sr, 2) AS sr_change
FROM first_last fl
JOIN dim_players p ON p.player_id = fl.batter_id
WHERE fl.seasons >= 5
ORDER BY sr_change DESC
LIMIT 20;


-- name: all_rounders
-- question: Who contributes with both bat and ball?
-- note: no composite "impact" score is invented - both specialist records are
--       shown side by side and the reader judges the trade-off.
SELECT b.player_name,
       b.matches          AS matches,
       b.runs,
       b.average          AS batting_average,
       b.strike_rate      AS batting_sr,
       w.wickets,
       w.economy,
       w.average          AS bowling_average
FROM agg_batting_summary b
JOIN agg_bowling_summary w ON w.player_id = b.player_id
WHERE b.runs >= 1000
  AND w.wickets >= 50
ORDER BY b.runs DESC;


-- name: phase_bowling_profiles
-- question: Which bowlers take wickets in each phase (minimum 500 balls)?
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
ranked AS (
    SELECT phase_bowling.*,
           ROW_NUMBER() OVER (PARTITION BY phase ORDER BY wickets DESC) AS rn
    FROM phase_bowling
    WHERE balls >= 500
)
SELECT r.phase,
       p.player_name,
       r.balls,
       r.runs_conceded,
       r.wickets,
       ROUND(r.runs_conceded / NULLIF(r.balls, 0) * 6, 2) AS economy
FROM ranked r
JOIN dim_players p ON p.player_id = r.bowler_id
WHERE r.rn <= 5
ORDER BY r.phase_order, r.wickets DESC;


-- name: head_to_head
-- question: The strongest and weakest head-to-head records (20+ meetings).
WITH pairs AS (
    SELECT team1_id AS team_id, team2_id AS opponent_id, winner_id, is_no_result
    FROM fact_matches
    UNION ALL
    SELECT team2_id AS team_id, team1_id AS opponent_id, winner_id, is_no_result
    FROM fact_matches
)
SELECT t.team_name,
       o.team_name                        AS opponent,
       COUNT(*)                           AS matches,
       SUM(p.winner_id = p.team_id)       AS wins,
       ROUND(SUM(p.winner_id = p.team_id)
             / NULLIF(COUNT(*) - SUM(p.is_no_result = 1), 0) * 100, 2) AS win_pct
FROM pairs p
JOIN dim_teams t ON t.team_id = p.team_id
JOIN dim_teams o ON o.team_id = p.opponent_id
GROUP BY t.team_id, t.team_name, o.team_id, o.team_name
HAVING COUNT(*) >= 20
ORDER BY matches DESC, win_pct DESC;


-- name: super_over_matches
-- question: Every match that needed a super over, and who won it.
SELECT m.match_id,
       m.season,
       m.match_date,
       t1.team_name AS team1,
       t2.team_name AS team2,
       wt.team_name AS winner,
       v.venue_name
FROM fact_matches m
JOIN dim_teams t1 ON t1.team_id = m.team1_id
JOIN dim_teams t2 ON t2.team_id = m.team2_id
LEFT JOIN dim_teams wt ON wt.team_id = m.winner_id
JOIN dim_venues v ON v.venue_id = m.venue_id
WHERE m.has_super_over = 1
ORDER BY m.match_date;
