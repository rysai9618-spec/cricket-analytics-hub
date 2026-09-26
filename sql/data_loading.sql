-- ===========================================================================
-- Cricket Analytics Hub - aggregate loading
-- ===========================================================================
-- Populates agg_batting_summary and agg_bowling_summary from the fact tables.
-- Run this AFTER scripts/build_database.py has loaded the dimensions and facts.
--
-- The cricket rules encoded in Phase 2 are applied here in SQL, not assumed:
--   * is_super_over = 0        -> super-over innings are excluded from records
--   * is_ball_faced            -> a no-ball counts as a ball faced, a wide does not
--   * bowler_runs              -> runs conceded exclude byes and leg-byes
--   * is_bowler_wicket         -> run outs are never credited to the bowler
--   * is_batter_dismissal      -> retired hurt does not count as a dismissal
--
-- Both statements are idempotent: they clear the target table first.
-- ===========================================================================

USE cricket_analytics;

-- ---------------------------------------------------------------------------
-- Batting
-- ---------------------------------------------------------------------------
-- "Innings" is counted from appearances, not from batting rows, so a batter who
-- came in but never faced a ball still counts as having played an innings.

DELETE FROM agg_batting_summary;

INSERT INTO agg_batting_summary
    (player_id, player_name, matches, innings, not_outs, runs, balls_faced,
     dismissals, average, strike_rate, fours, sixes, fifties, hundreds, highest_score)
WITH innings_runs AS (
    SELECT match_id,
           innings_no,
           batter_id            AS player_id,
           SUM(runs_off_bat)    AS runs,
           SUM(is_ball_faced)   AS balls_faced,
           SUM(is_boundary_4)   AS fours,
           SUM(is_boundary_6)   AS sixes
    FROM fact_deliveries
    WHERE is_super_over = 0
    GROUP BY match_id, innings_no, batter_id
),
appearances AS (
    SELECT match_id, innings_no, batter_id AS player_id
    FROM fact_deliveries WHERE is_super_over = 0
    UNION
    SELECT match_id, innings_no, non_striker_id
    FROM fact_deliveries WHERE is_super_over = 0 AND non_striker_id IS NOT NULL
    UNION
    SELECT match_id, innings_no, player_out_id
    FROM fact_deliveries WHERE is_super_over = 0 AND player_out_id IS NOT NULL
),
dismissals AS (
    SELECT player_out_id AS player_id, COUNT(*) AS dismissals
    FROM fact_deliveries
    WHERE is_super_over = 0
      AND is_batter_dismissal = 1
      AND player_out_id IS NOT NULL
    GROUP BY player_out_id
),
squad_counts AS (
    SELECT player_id, COUNT(DISTINCT match_id) AS matches
    FROM fact_squads
    GROUP BY player_id
)
SELECT p.player_id,
       p.player_name,
       COALESCE(sq.matches, 0)                        AS matches,
       COUNT(*)                                       AS innings,
       COUNT(*) - COALESCE(d.dismissals, 0)           AS not_outs,
       COALESCE(SUM(ir.runs), 0)                      AS runs,
       COALESCE(SUM(ir.balls_faced), 0)               AS balls_faced,
       COALESCE(d.dismissals, 0)                      AS dismissals,
       ROUND(SUM(ir.runs) / NULLIF(d.dismissals, 0), 2)                        AS average,
       ROUND(SUM(ir.runs) / NULLIF(SUM(ir.balls_faced), 0) * 100, 2)           AS strike_rate,
       COALESCE(SUM(ir.fours), 0)                     AS fours,
       COALESCE(SUM(ir.sixes), 0)                     AS sixes,
       SUM(CASE WHEN ir.runs BETWEEN 50 AND 99 THEN 1 ELSE 0 END)  AS fifties,
       SUM(CASE WHEN ir.runs >= 100 THEN 1 ELSE 0 END)             AS hundreds,
       COALESCE(MAX(ir.runs), 0)                      AS highest_score
FROM appearances a
JOIN dim_players p
     ON p.player_id = a.player_id
LEFT JOIN innings_runs ir
     ON ir.match_id = a.match_id
    AND ir.innings_no = a.innings_no
    AND ir.player_id = a.player_id
LEFT JOIN dismissals d
     ON d.player_id = a.player_id
LEFT JOIN squad_counts sq
     ON sq.player_id = a.player_id
GROUP BY p.player_id, p.player_name, d.dismissals, sq.matches;

-- ---------------------------------------------------------------------------
-- Bowling
-- ---------------------------------------------------------------------------
-- Best figures are picked with ROW_NUMBER: most wickets first, then fewest runs.

DELETE FROM agg_bowling_summary;

INSERT INTO agg_bowling_summary
    (player_id, player_name, matches, innings, balls, runs_conceded, wickets,
     economy, average, strike_rate, dot_balls, four_wicket_hauls, five_wicket_hauls,
     best_bowling_wickets, best_bowling_runs)
WITH career AS (
    SELECT bowler_id               AS player_id,
           COUNT(DISTINCT match_id, innings_no) AS innings,
           SUM(is_legal_delivery)  AS balls,
           SUM(bowler_runs)        AS runs_conceded,
           SUM(is_bowler_wicket)   AS wickets,
           SUM(is_dot_ball)        AS dot_balls
    FROM fact_deliveries
    WHERE is_super_over = 0
    GROUP BY bowler_id
),
per_innings AS (
    SELECT bowler_id             AS player_id,
           match_id,
           innings_no,
           SUM(is_bowler_wicket) AS wickets,
           SUM(bowler_runs)      AS runs_conceded
    FROM fact_deliveries
    WHERE is_super_over = 0
    GROUP BY bowler_id, match_id, innings_no
),
hauls AS (
    SELECT player_id,
           SUM(CASE WHEN wickets = 4 THEN 1 ELSE 0 END)  AS four_wicket_hauls,
           SUM(CASE WHEN wickets >= 5 THEN 1 ELSE 0 END) AS five_wicket_hauls
    FROM per_innings
    GROUP BY player_id
),
best AS (
    SELECT player_id, wickets, runs_conceded
    FROM (
        SELECT player_id,
               wickets,
               runs_conceded,
               ROW_NUMBER() OVER (PARTITION BY player_id
                                  ORDER BY wickets DESC, runs_conceded ASC) AS rn
        FROM per_innings
    ) ranked
    WHERE rn = 1
),
squad_counts AS (
    SELECT player_id, COUNT(DISTINCT match_id) AS matches
    FROM fact_squads
    GROUP BY player_id
)
SELECT c.player_id,
       p.player_name,
       COALESCE(sq.matches, 0)                                   AS matches,
       c.innings,
       c.balls,
       c.runs_conceded,
       c.wickets,
       ROUND(c.runs_conceded / NULLIF(c.balls, 0) * 6, 2)        AS economy,
       ROUND(c.runs_conceded / NULLIF(c.wickets, 0), 2)          AS average,
       ROUND(c.balls / NULLIF(c.wickets, 0), 2)                  AS strike_rate,
       c.dot_balls,
       COALESCE(h.four_wicket_hauls, 0)                          AS four_wicket_hauls,
       COALESCE(h.five_wicket_hauls, 0)                          AS five_wicket_hauls,
       b.wickets                                                 AS best_bowling_wickets,
       b.runs_conceded                                           AS best_bowling_runs
FROM career c
JOIN dim_players p
     ON p.player_id = c.player_id
LEFT JOIN hauls h
     ON h.player_id = c.player_id
LEFT JOIN best b
     ON b.player_id = c.player_id
LEFT JOIN squad_counts sq
     ON sq.player_id = c.player_id;


-- ===========================================================================
-- Alternative: loading the fact tables with pure SQL (LOAD DATA LOCAL INFILE)
-- ===========================================================================
-- scripts/build_database.py loads the facts with parameterised batched inserts,
-- which needs no server configuration. The SQL-only route is faster on very
-- large datasets but needs three things first:
--
--   1. The server must allow it:     SET GLOBAL local_infile = 1;
--      and the client must connect with local_infile enabled.
--   2. The files must be reachable by the client and permitted by
--      secure_file_priv.
--   3. The CSVs carry business keys (Cricsheet person_id, canonical team and
--      venue names), NOT the surrogate ids in the facts. So they must be staged
--      and joined, exactly as the outline below shows. Loading them straight
--      into the fact tables would break the foreign keys.
--
-- Outline:
--
--   CREATE TABLE stage_deliveries LIKE fact_deliveries;   -- then drop the
--                                                         -- AUTO_INCREMENT/FKs
--   LOAD DATA LOCAL INFILE 'data/processed/deliveries_enriched.csv'
--   INTO TABLE stage_deliveries
--   FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
--   LINES TERMINATED BY '\n'
--   IGNORE 1 LINES
--   (@match_id, @innings_no, @batting_team, @bowling_team, @batter, @bowler, ...)
--   SET batting_team_id = (SELECT team_id FROM dim_teams WHERE team_name = @batting_team),
--       bowling_team_id = (SELECT team_id FROM dim_teams WHERE team_name = @bowling_team),
--       batter_id       = (SELECT player_id FROM dim_players WHERE person_id = @batter),
--       bowler_id       = (SELECT player_id FROM dim_players WHERE person_id = @bowler);
--
--   INSERT INTO fact_deliveries SELECT * FROM stage_deliveries;
--   DROP TABLE stage_deliveries;
--
-- Per-row correlated subqueries make this slow for 295k rows; the batched
-- inserts in build_database.py resolve the ids once with a hash join instead.
-- ===========================================================================
