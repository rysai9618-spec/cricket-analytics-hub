-- ===========================================================================
-- Cricket Analytics Hub - team queries
-- ===========================================================================
-- Read-only analytical queries over team results and scoring. Tagged with
-- "-- name: <slug>" for scripts/run_queries.py (results saved to
-- data/output/sql/team_queries/<slug>.csv).
--
-- Win-percentage convention (see reports/metric_definitions.md):
--   win_pct            = wins / decided,      decided = matches - no_results
--   win_pct_excl_ties  = wins / (decided - ties)
-- A tied match is credited to its super-over winner, so it counts as decided in
-- win_pct but is removed entirely in the stricter column. No-results are never
-- losses and are excluded from both denominators.
-- ===========================================================================


-- ---------------------------------------------------------------------------
-- Basic
-- ---------------------------------------------------------------------------

-- name: team_win_records
-- question: Full win/loss record and both win-percentage readings per team.
-- technique: a UNION ALL gives one row per team per match, then roll up.
WITH team_matches AS (
    SELECT match_id, team1_id AS team_id, winner_id, is_tie, is_no_result
    FROM fact_matches
    UNION ALL
    SELECT match_id, team2_id AS team_id, winner_id, is_tie, is_no_result
    FROM fact_matches
)
SELECT t.team_name,
       COUNT(*)                                       AS matches,
       SUM(tm.team_id = tm.winner_id)                 AS won,
       SUM(tm.is_tie = 1)                             AS tied,
       SUM(tm.is_no_result = 1)                       AS no_result,
       COUNT(*) - SUM(tm.is_no_result = 1)            AS decided,
       ROUND(SUM(tm.team_id = tm.winner_id)
             / NULLIF(COUNT(*) - SUM(tm.is_no_result = 1), 0) * 100, 2) AS win_pct,
       ROUND(SUM(tm.team_id = tm.winner_id)
             / NULLIF(COUNT(*) - SUM(tm.is_no_result = 1) - SUM(tm.is_tie = 1), 0) * 100, 2) AS win_pct_excl_ties
FROM team_matches tm
JOIN dim_teams t ON t.team_id = tm.team_id
GROUP BY t.team_id, t.team_name
ORDER BY win_pct DESC;


-- name: team_scoring_summary
-- question: Batting output per team, in the format (innings) they bat.
-- note: lowest_score ignores innings shorter than 10 overs, so a rain-abandoned
--       2-run innings does not become a team record.
WITH team_innings AS (
    SELECT d.match_id,
           d.innings_no,
           d.batting_team_id AS team_id,
           SUM(d.runs_total)        AS runs,
           SUM(d.is_legal_delivery) AS legal_balls
    FROM fact_deliveries d
    WHERE d.is_super_over = 0
    GROUP BY d.match_id, d.innings_no, d.batting_team_id
)
SELECT t.team_name,
       COUNT(*)                                   AS innings,
       SUM(ti.runs)                               AS total_runs,
       ROUND(AVG(ti.runs), 2)                     AS avg_score,
       MAX(ti.runs)                               AS highest_score,
       MIN(CASE WHEN ti.legal_balls >= 60 THEN ti.runs END) AS lowest_score
FROM team_innings ti
JOIN dim_teams t ON t.team_id = ti.team_id
GROUP BY t.team_id, t.team_name
ORDER BY avg_score DESC;


-- ---------------------------------------------------------------------------
-- Intermediate
-- ---------------------------------------------------------------------------

-- name: highest_team_totals
-- question: The biggest innings totals ever posted, and against whom.
WITH team_innings AS (
    SELECT d.match_id,
           d.innings_no,
           d.batting_team_id  AS team_id,
           d.bowling_team_id  AS opponent_id,
           SUM(d.runs_total)         AS runs,
           SUM(d.is_batter_dismissal) AS wickets,
           SUM(d.is_legal_delivery)  AS legal_balls
    FROM fact_deliveries d
    WHERE d.is_super_over = 0
    GROUP BY d.match_id, d.innings_no, d.batting_team_id, d.bowling_team_id
)
SELECT m.season,
       m.match_date,
       t.team_name,
       o.team_name AS opposition,
       ti.innings_no,
       ti.runs AS score,
       ti.wickets,
       ti.legal_balls
FROM team_innings ti
JOIN dim_teams t ON t.team_id = ti.team_id
JOIN dim_teams o ON o.team_id = ti.opponent_id
JOIN fact_matches m ON m.match_id = ti.match_id
ORDER BY ti.runs DESC
LIMIT 20;


-- name: batting_first_vs_chasing
-- question: Is it better to set a total or to chase?
WITH team_innings AS (
    SELECT d.match_id, d.innings_no, d.batting_team_id AS team_id
    FROM fact_deliveries d
    WHERE d.is_super_over = 0
    GROUP BY d.match_id, d.innings_no, d.batting_team_id
)
SELECT CASE ti.innings_no WHEN 1 THEN 'Batting first' ELSE 'Chasing' END AS role,
       COUNT(*)                                    AS innings,
       SUM(m.winner_id = ti.team_id)               AS wins,
       ROUND(SUM(m.winner_id = ti.team_id)
             / NULLIF(SUM(m.is_no_result = 0), 0) * 100, 2) AS win_pct
FROM team_innings ti
JOIN fact_matches m ON m.match_id = ti.match_id
GROUP BY ti.innings_no
ORDER BY ti.innings_no;


-- name: toss_impact
-- question: Does winning the toss and choosing a certain way pay off?
WITH team_matches AS (
    SELECT match_id, team1_id AS team_id, toss_winner_id, toss_decision, winner_id, is_no_result
    FROM fact_matches
    UNION ALL
    SELECT match_id, team2_id AS team_id, toss_winner_id, toss_decision, winner_id, is_no_result
    FROM fact_matches
)
SELECT tm.toss_decision,
       COUNT(*)                                       AS toss_wins,
       SUM(tm.team_id = tm.toss_winner_id
           AND tm.team_id = tm.winner_id)             AS converted_to_match_win,
       ROUND(SUM(tm.team_id = tm.toss_winner_id
                 AND tm.team_id = tm.winner_id)
             / NULLIF(SUM(tm.team_id = tm.toss_winner_id
                          AND tm.is_no_result = 0), 0) * 100, 2) AS toss_winner_win_pct
FROM team_matches tm
WHERE tm.team_id = tm.toss_winner_id
  AND tm.toss_decision IS NOT NULL
GROUP BY tm.toss_decision
ORDER BY tm.toss_decision;


-- name: season_standings
-- question: Win percentage per team per season (season-wise league table).
WITH team_matches AS (
    SELECT match_id, season, team1_id AS team_id, winner_id, is_no_result
    FROM fact_matches
    UNION ALL
    SELECT match_id, season, team2_id AS team_id, winner_id, is_no_result
    FROM fact_matches
)
SELECT tm.season,
       t.team_name,
       COUNT(*)                                       AS matches,
       SUM(tm.winner_id = tm.team_id)                 AS won,
       ROUND(SUM(tm.winner_id = tm.team_id)
             / NULLIF(COUNT(*) - SUM(tm.is_no_result = 1), 0) * 100, 2) AS win_pct
FROM team_matches tm
JOIN dim_teams t ON t.team_id = tm.team_id
GROUP BY tm.season, t.team_id, t.team_name
HAVING COUNT(*) >= 5
ORDER BY tm.season, win_pct DESC;


-- name: biggest_run_margins
-- question: The most one-sided victories by runs.
SELECT m.season,
       wt.team_name                    AS winner,
       lt.team_name                    AS loser,
       m.margin_runs,
       v.venue_name
FROM fact_matches m
JOIN dim_teams wt ON wt.team_id = m.winner_id
JOIN dim_teams lt ON lt.team_id = CASE WHEN m.team1_id = m.winner_id THEN m.team2_id ELSE m.team1_id END
JOIN dim_venues v ON v.venue_id = m.venue_id
WHERE m.result_type = 'win'
  AND m.margin_runs IS NOT NULL
ORDER BY m.margin_runs DESC
LIMIT 15;


-- name: biggest_wicket_margins
-- question: The most one-sided victories by wickets (with balls to spare).
SELECT m.season,
       wt.team_name           AS winner,
       lt.team_name           AS loser,
       m.margin_wickets,
       v.venue_name
FROM fact_matches m
JOIN dim_teams wt ON wt.team_id = m.winner_id
JOIN dim_teams lt ON lt.team_id = CASE WHEN m.team1_id = m.winner_id THEN m.team2_id ELSE m.team1_id END
JOIN dim_venues v ON v.venue_id = m.venue_id
WHERE m.result_type = 'win'
  AND m.margin_wickets IS NOT NULL
ORDER BY m.margin_wickets DESC, m.match_date DESC
LIMIT 15;
