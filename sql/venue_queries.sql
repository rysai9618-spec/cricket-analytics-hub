-- ===========================================================================
-- Cricket Analytics Hub - venue queries
-- ===========================================================================
-- Read-only analytical queries over how grounds play. Tagged with
-- "-- name: <slug>" for scripts/run_queries.py (results saved to
-- data/output/sql/venue_queries/<slug>.csv).
--
-- venue_batting_index reproduces the documented classification from
-- reports/metric_definitions.md:
--   0.6 * (venue avg 1st-innings score / league median)
-- + 0.4 * (venue run rate / league median), then terciles.
-- Venues with fewer than 10 matches are left out as an insufficient sample.
-- ===========================================================================


-- ---------------------------------------------------------------------------
-- Basic
-- ---------------------------------------------------------------------------

-- name: matches_per_venue
-- question: How many matches has each ground hosted?
SELECT v.venue_name,
       v.city,
       COUNT(*) AS matches
FROM fact_matches m
JOIN dim_venues v ON v.venue_id = m.venue_id
GROUP BY v.venue_id, v.venue_name, v.city
ORDER BY matches DESC;


-- name: venue_scoring
-- question: How high-scoring is each ground (minimum 10 matches)?
-- formula: run_rate = runs / legal balls * 6, across both innings.
WITH team_innings AS (
    SELECT d.match_id,
           d.innings_no,
           SUM(d.runs_total)        AS runs,
           SUM(d.is_legal_delivery) AS balls
    FROM fact_deliveries d
    WHERE d.is_super_over = 0
    GROUP BY d.match_id, d.innings_no
)
SELECT v.venue_name,
       v.city,
       COUNT(DISTINCT m.match_id)                              AS matches,
       ROUND(AVG(CASE WHEN ti.innings_no = 1 THEN ti.runs END), 2) AS avg_first_innings_score,
       ROUND(SUM(ti.runs) / NULLIF(SUM(ti.balls), 0) * 6, 2)   AS run_rate
FROM fact_matches m
JOIN dim_venues v ON v.venue_id = m.venue_id
JOIN team_innings ti ON ti.match_id = m.match_id
GROUP BY v.venue_id, v.venue_name, v.city
HAVING COUNT(DISTINCT m.match_id) >= 10
ORDER BY avg_first_innings_score DESC;


-- ---------------------------------------------------------------------------
-- Intermediate
-- ---------------------------------------------------------------------------

-- name: highest_scores_by_venue
-- question: The highest innings totals, and the ground they were made on.
WITH team_innings AS (
    SELECT d.match_id,
           d.batting_team_id AS team_id,
           SUM(d.runs_total) AS runs
    FROM fact_deliveries d
    WHERE d.is_super_over = 0
    GROUP BY d.match_id, d.innings_no, d.batting_team_id
)
SELECT v.venue_name,
       t.team_name,
       ti.runs AS score,
       m.season
FROM team_innings ti
JOIN fact_matches m ON m.match_id = ti.match_id
JOIN dim_venues v ON v.venue_id = m.venue_id
JOIN dim_teams t ON t.team_id = ti.team_id
ORDER BY ti.runs DESC
LIMIT 20;


-- name: chasing_success_by_venue
-- question: At which grounds does batting second win most often (min 10 matches)?
WITH chase AS (
    SELECT d.match_id, d.batting_team_id AS chase_team_id
    FROM fact_deliveries d
    WHERE d.is_super_over = 0
      AND d.innings_no = 2
    GROUP BY d.match_id, d.batting_team_id
)
SELECT v.venue_name,
       COUNT(*)                                     AS matches,
       SUM(m.winner_id = c.chase_team_id)           AS chasing_wins,
       ROUND(SUM(m.winner_id = c.chase_team_id)
             / NULLIF(SUM(m.is_no_result = 0), 0) * 100, 2) AS chasing_win_pct
FROM chase c
JOIN fact_matches m ON m.match_id = c.match_id
JOIN dim_venues v ON v.venue_id = m.venue_id
GROUP BY v.venue_id, v.venue_name
HAVING COUNT(*) >= 10
ORDER BY chasing_win_pct DESC;


-- ---------------------------------------------------------------------------
-- Advanced
-- ---------------------------------------------------------------------------

-- name: venue_batting_index
-- question: Which grounds favour batters, from what actually happened there?
-- technique: the two medians are found with a row-number/off-set trick, because
--            MySQL 8.0 has no MEDIAN() function.
WITH team_innings AS (
    SELECT d.match_id,
           d.innings_no,
           SUM(d.runs_total)        AS runs,
           SUM(d.is_legal_delivery) AS balls
    FROM fact_deliveries d
    WHERE d.is_super_over = 0
    GROUP BY d.match_id, d.innings_no
),
venue_stats AS (
    SELECT v.venue_id,
           v.venue_name,
           COUNT(DISTINCT m.match_id)                              AS matches,
           AVG(CASE WHEN ti.innings_no = 1 THEN ti.runs END)       AS avg_first,
           SUM(ti.runs) / NULLIF(SUM(ti.balls), 0) * 6             AS run_rate
    FROM fact_matches m
    JOIN dim_venues v ON v.venue_id = m.venue_id
    JOIN team_innings ti ON ti.match_id = m.match_id
    GROUP BY v.venue_id, v.venue_name
    HAVING COUNT(DISTINCT m.match_id) >= 10
),
medians AS (
    SELECT
        (SELECT AVG(x) FROM (
            SELECT avg_first AS x,
                   ROW_NUMBER() OVER (ORDER BY avg_first) AS rn,
                   COUNT(*) OVER ()                        AS c
            FROM venue_stats
        ) s WHERE rn IN (FLOOR((c + 1) / 2), CEIL((c + 1) / 2))) AS median_score,
        (SELECT AVG(x) FROM (
            SELECT run_rate AS x,
                   ROW_NUMBER() OVER (ORDER BY run_rate) AS rn,
                   COUNT(*) OVER ()                       AS c
            FROM venue_stats
        ) r WHERE rn IN (FLOOR((c + 1) / 2), CEIL((c + 1) / 2))) AS median_rr
),
scored AS (
    SELECT vs.*,
           ROUND(0.6 * (vs.avg_first / (SELECT median_score FROM medians))
               + 0.4 * (vs.run_rate  / (SELECT median_rr    FROM medians)), 3) AS venue_index
    FROM venue_stats vs
)
SELECT venue_name,
       matches,
       ROUND(avg_first, 2) AS avg_first_innings_score,
       ROUND(run_rate, 2)  AS run_rate,
       venue_index,
       CASE NTILE(3) OVER (ORDER BY venue_index)
            WHEN 1 THEN 'Bowling-friendly'
            WHEN 2 THEN 'Balanced'
            ELSE 'Batting-friendly'
       END AS classification
FROM scored
ORDER BY venue_index DESC;


-- name: venue_phase_run_rates
-- question: How do the three phases play at the biggest grounds (20+ matches)?
WITH phase_scoring AS (
    SELECT m.venue_id,
           d.phase,
           d.phase_order,
           SUM(d.runs_total)        AS runs,
           SUM(d.is_legal_delivery) AS balls
    FROM fact_deliveries d
    JOIN fact_matches m ON m.match_id = d.match_id
    WHERE d.is_super_over = 0
    GROUP BY m.venue_id, d.phase, d.phase_order
)
SELECT v.venue_name,
       ps.phase,
       ps.phase_order,
       ROUND(ps.runs / NULLIF(ps.balls, 0) * 6, 2) AS run_rate
FROM phase_scoring ps
JOIN dim_venues v ON v.venue_id = ps.venue_id
JOIN (
    SELECT venue_id
    FROM fact_matches
    GROUP BY venue_id
    HAVING COUNT(*) >= 20
) busiest ON busiest.venue_id = ps.venue_id
ORDER BY v.venue_name, ps.phase_order;
