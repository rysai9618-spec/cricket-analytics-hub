-- ===========================================================================
-- Cricket Analytics Hub - MySQL schema
-- ===========================================================================
-- Star-style relational model for IPL ball-by-ball data.
--
-- Design notes
--   * Surrogate integer keys are used on every dimension. Fact tables join on
--     ids, never on names, so a rename is a one-row change in a dimension.
--   * Cricsheet's person id is kept as a business key on dim_players. It is the
--     only safe identifier: one display name ("Harmeet Singh") can belong to two
--     different people, and one person can appear under several display names.
--   * Raw team and venue spellings are preserved in dim_team_names and
--     dim_venue_names so the canonicalisation is auditable and no information
--     is lost, while the facts stay clean.
--   * No DROP statements. Table creation is idempotent; scripts/build_database.py
--     is the only thing that removes tables, and only inside this database.
--
-- Engine: InnoDB throughout, for foreign keys and transactions.
-- Charset: utf8mb4.
-- ===========================================================================

CREATE DATABASE IF NOT EXISTS cricket_analytics
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE cricket_analytics;

-- ---------------------------------------------------------------------------
-- Dimensions
-- ---------------------------------------------------------------------------

-- One row per canonical franchise (19 raw names collapse to 15 franchises).
CREATE TABLE IF NOT EXISTS dim_teams (
    team_id     INT AUTO_INCREMENT PRIMARY KEY,
    team_name   VARCHAR(80) NOT NULL,
    is_defunct  TINYINT(1) NOT NULL DEFAULT 0,
    UNIQUE KEY uq_team_name (team_name)
) ENGINE=InnoDB;

-- Audit trail: which raw spellings map onto which franchise.
CREATE TABLE IF NOT EXISTS dim_team_names (
    name_id   INT AUTO_INCREMENT PRIMARY KEY,
    team_id   INT NOT NULL,
    raw_name  VARCHAR(80) NOT NULL,
    UNIQUE KEY uq_raw_team_name (raw_name),
    KEY idx_team_names_team (team_id),
    CONSTRAINT fk_team_names_team
        FOREIGN KEY (team_id) REFERENCES dim_teams (team_id)
) ENGINE=InnoDB;

-- One row per physical ground (60 raw spellings collapse to 36 grounds).
CREATE TABLE IF NOT EXISTS dim_venues (
    venue_id    INT AUTO_INCREMENT PRIMARY KEY,
    venue_name  VARCHAR(150) NOT NULL,
    city        VARCHAR(60) NULL,
    UNIQUE KEY uq_venue_name (venue_name),
    KEY idx_venue_city (city)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS dim_venue_names (
    name_id   INT AUTO_INCREMENT PRIMARY KEY,
    venue_id  INT NOT NULL,
    raw_name  VARCHAR(150) NOT NULL,
    UNIQUE KEY uq_raw_venue_name (raw_name),
    KEY idx_venue_names_venue (venue_id),
    CONSTRAINT fk_venue_names_venue
        FOREIGN KEY (venue_id) REFERENCES dim_venues (venue_id)
) ENGINE=InnoDB;

-- One row per person who played. person_id is Cricsheet's registry id.
CREATE TABLE IF NOT EXISTS dim_players (
    player_id      INT AUTO_INCREMENT PRIMARY KEY,
    person_id      CHAR(8) NOT NULL,
    player_name    VARCHAR(80) NOT NULL,
    name_variants  VARCHAR(250) NULL,
    UNIQUE KEY uq_person_id (person_id),
    UNIQUE KEY uq_player_name (player_name),
    KEY idx_player_name (player_name)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------------
-- Facts
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS fact_matches (
    match_id        VARCHAR(12) NOT NULL,
    season          SMALLINT NOT NULL,
    match_date      DATE NOT NULL,
    venue_id        INT NOT NULL,
    team1_id        INT NOT NULL,
    team2_id        INT NOT NULL,
    toss_winner_id  INT NULL,
    toss_decision   VARCHAR(10) NULL,
    winner_id       INT NULL,
    result_type     VARCHAR(12) NOT NULL,
    margin_runs     SMALLINT NULL,
    margin_wickets  SMALLINT NULL,
    method          VARCHAR(10) NULL,
    is_tie          TINYINT(1) NOT NULL DEFAULT 0,
    is_no_result    TINYINT(1) NOT NULL DEFAULT 0,
    has_super_over  TINYINT(1) NOT NULL DEFAULT 0,
    overs_limit     TINYINT NULL,
    PRIMARY KEY (match_id),
    KEY idx_matches_season (season),
    KEY idx_matches_date (match_date),
    KEY idx_matches_venue (venue_id),
    KEY idx_matches_team1 (team1_id),
    KEY idx_matches_team2 (team2_id),
    KEY idx_matches_winner (winner_id),
    CONSTRAINT fk_matches_venue  FOREIGN KEY (venue_id)       REFERENCES dim_venues (venue_id),
    CONSTRAINT fk_matches_team1  FOREIGN KEY (team1_id)       REFERENCES dim_teams (team_id),
    CONSTRAINT fk_matches_team2  FOREIGN KEY (team2_id)       REFERENCES dim_teams (team_id),
    CONSTRAINT fk_matches_toss   FOREIGN KEY (toss_winner_id) REFERENCES dim_teams (team_id),
    CONSTRAINT fk_matches_winner FOREIGN KEY (winner_id)      REFERENCES dim_teams (team_id)
) ENGINE=InnoDB;

-- The grain is one row per legal-or-illegal delivery.
CREATE TABLE IF NOT EXISTS fact_deliveries (
    delivery_id         INT AUTO_INCREMENT PRIMARY KEY,
    match_id            VARCHAR(12) NOT NULL,
    innings_no          TINYINT NOT NULL,
    over_no             TINYINT NOT NULL,
    ball_in_over        TINYINT NOT NULL,
    delivery_seq        SMALLINT NOT NULL,
    batting_team_id     INT NOT NULL,
    bowling_team_id     INT NOT NULL,
    batter_id           INT NOT NULL,
    bowler_id           INT NOT NULL,
    non_striker_id      INT NULL,
    runs_off_bat        TINYINT NOT NULL DEFAULT 0,
    runs_extras         TINYINT NOT NULL DEFAULT 0,
    runs_total          TINYINT NOT NULL DEFAULT 0,
    bowler_runs         TINYINT NOT NULL DEFAULT 0,
    wides               TINYINT NOT NULL DEFAULT 0,
    noballs             TINYINT NOT NULL DEFAULT 0,
    byes                TINYINT NOT NULL DEFAULT 0,
    legbyes             TINYINT NOT NULL DEFAULT 0,
    penalty             TINYINT NOT NULL DEFAULT 0,
    is_legal_delivery   TINYINT(1) NOT NULL,
    is_ball_faced       TINYINT(1) NOT NULL,
    is_dot_ball         TINYINT(1) NOT NULL,
    is_boundary_4       TINYINT(1) NOT NULL,
    is_boundary_6       TINYINT(1) NOT NULL,
    is_wicket           TINYINT(1) NOT NULL,
    is_bowler_wicket    TINYINT(1) NOT NULL,
    is_batter_dismissal TINYINT(1) NOT NULL,
    wicket_kind         VARCHAR(30) NULL,
    player_out_id       INT NULL,
    fielder_1           VARCHAR(80) NULL,
    phase               VARCHAR(12) NOT NULL,
    phase_order         TINYINT NOT NULL,
    is_super_over       TINYINT(1) NOT NULL DEFAULT 0,
    -- Position within the innings is the real key: an illegal delivery repeats
    -- the previous ball number, so (over_no, ball_in_over) is not unique.
    UNIQUE KEY uq_delivery_position (match_id, innings_no, delivery_seq),
    KEY idx_del_batter (batter_id),
    KEY idx_del_bowler (bowler_id),
    KEY idx_del_match (match_id),
    KEY idx_del_phase (phase),
    KEY idx_del_bowler_phase (bowler_id, phase),
    KEY idx_del_batter_phase (batter_id, phase),
    CONSTRAINT fk_del_match     FOREIGN KEY (match_id)         REFERENCES fact_matches (match_id),
    CONSTRAINT fk_del_bat_team  FOREIGN KEY (batting_team_id)  REFERENCES dim_teams (team_id),
    CONSTRAINT fk_del_bowl_team FOREIGN KEY (bowling_team_id)  REFERENCES dim_teams (team_id),
    CONSTRAINT fk_del_batter    FOREIGN KEY (batter_id)        REFERENCES dim_players (player_id),
    CONSTRAINT fk_del_bowler    FOREIGN KEY (bowler_id)        REFERENCES dim_players (player_id),
    CONSTRAINT fk_del_nonstrike FOREIGN KEY (non_striker_id)   REFERENCES dim_players (player_id),
    CONSTRAINT fk_del_playerout FOREIGN KEY (player_out_id)    REFERENCES dim_players (player_id)
) ENGINE=InnoDB;

-- Playing XI per match. This is the only correct source for "matches played".
CREATE TABLE IF NOT EXISTS fact_squads (
    match_id   VARCHAR(12) NOT NULL,
    team_id    INT NOT NULL,
    player_id  INT NOT NULL,
    PRIMARY KEY (match_id, team_id, player_id),
    KEY idx_squads_player (player_id),
    KEY idx_squads_team (team_id),
    CONSTRAINT fk_squads_match  FOREIGN KEY (match_id)  REFERENCES fact_matches (match_id),
    CONSTRAINT fk_squads_team   FOREIGN KEY (team_id)   REFERENCES dim_teams (team_id),
    CONSTRAINT fk_squads_player FOREIGN KEY (player_id) REFERENCES dim_players (player_id)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------------
-- Aggregate tables
-- ---------------------------------------------------------------------------
-- Populated by sql/data_loading.sql after the facts are loaded. Kept as tables
-- rather than views so Power BI reads one short table instead of scanning
-- 295k delivery rows. All cricket rules (super over exclusion, no-ball counted
-- as a ball faced, run outs not credited to the bowler) are applied in the SQL.
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS agg_batting_summary (
    player_id      INT NOT NULL,
    player_name    VARCHAR(80) NOT NULL,
    matches        INT NOT NULL DEFAULT 0,
    innings        INT NOT NULL DEFAULT 0,
    not_outs       INT NOT NULL DEFAULT 0,
    runs           INT NOT NULL DEFAULT 0,
    balls_faced    INT NOT NULL DEFAULT 0,
    dismissals     INT NOT NULL DEFAULT 0,
    average        DECIMAL(8,2) NULL,
    strike_rate    DECIMAL(8,2) NULL,
    fours          INT NOT NULL DEFAULT 0,
    sixes          INT NOT NULL DEFAULT 0,
    fifties        INT NOT NULL DEFAULT 0,
    hundreds       INT NOT NULL DEFAULT 0,
    highest_score  INT NOT NULL DEFAULT 0,
    PRIMARY KEY (player_id),
    KEY idx_aggbat_runs (runs),
    CONSTRAINT fk_aggbat_player
        FOREIGN KEY (player_id) REFERENCES dim_players (player_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS agg_bowling_summary (
    player_id        INT NOT NULL,
    player_name      VARCHAR(80) NOT NULL,
    matches          INT NOT NULL DEFAULT 0,
    innings          INT NOT NULL DEFAULT 0,
    balls            INT NOT NULL DEFAULT 0,
    runs_conceded    INT NOT NULL DEFAULT 0,
    wickets          INT NOT NULL DEFAULT 0,
    economy          DECIMAL(8,2) NULL,
    average          DECIMAL(8,2) NULL,
    strike_rate      DECIMAL(8,2) NULL,
    dot_balls        INT NOT NULL DEFAULT 0,
    four_wicket_hauls INT NOT NULL DEFAULT 0,
    five_wicket_hauls INT NOT NULL DEFAULT 0,
    best_bowling_wickets SMALLINT NULL,
    best_bowling_runs    SMALLINT NULL,
    PRIMARY KEY (player_id),
    KEY idx_aggbowl_wickets (wickets),
    CONSTRAINT fk_aggbowl_player
        FOREIGN KEY (player_id) REFERENCES dim_players (player_id)
) ENGINE=InnoDB;
