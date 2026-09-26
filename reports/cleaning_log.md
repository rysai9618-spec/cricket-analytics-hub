# Data Cleaning Log

Every decision applied by `src/data_cleaning.py`, with the counts that justified it. Raw data is never modified.


## Row counts

| Table | Rows |
| --- | --- |
| matches_raw.csv | 1,243 |
| deliveries_raw.csv | 295,732 |
| squads_raw.csv | 27,909 |
| cleaned_matches.csv | 1,243 |
| cleaned_deliveries.csv | 295,732 |
| cleaned_squads.csv | 27,909 |
| players.csv | 809 |

## Sources

- **raw data left untouched** — read from data/interim/; nothing in data/raw/ is modified
- **dataset scope** — men's Indian Premier League, Cricsheet ball-by-ball JSON

## Matches

- **season taken from the match date's calendar year** — the raw season label disagrees in 60 matches (2020/21 -> 2020); the date is authoritative
- **team names mapped to a canonical franchise** — 607 team slots renamed (e.g. Delhi Daredevils -> Delhi Capitals). Defunct clubs (Deccan Chargers, Kochi Tuskers Kerala, Gujarat Lions) are deliberately kept separate - they are different clubs, not renames
- **venues collapsed to a canonical ground** — 1243 of 1243 matches mapped; 0 unmapped. Cricsheet writes the same ground with city suffixes, area suffixes and historical names (Wankhede Stadium vs 'Wankhede Stadium, Mumbai'; Feroz Shah Kotla vs Arun Jaitley Stadium; Subrata Roy Sahara Stadium vs Maharashtra Cricket Association Stadium)
- **missing city filled from the venue's canonical city** — 51 matches had no city recorded (all Dubai/Sharjah)
- **tied matches credited to the super-over winner** — 16 tied matches carry `outcome.eliminator`; that winner is used (standard IPL record) while `is_tie` keeps the tie visible
- **no-result matches flagged, winner left null** — 9 matches had no winner; they are kept but must be excluded from win-percentage denominators
- **super overs, curtailed and flagged matches identified** — 16 matches contain a super over (flagged `has_super_over`); 6 matches had only one innings bowled; 8 matches are flagged `miscounted_overs` upstream by Cricsheet, so their over counts are not fully trustworthy

## Squads

- **squad (playing XI) table retained** — 27,909 rows. A player's 'matches' count can only be measured from the XI list, so this table is kept rather than inferred from appearances

## Players

- **duplicate display names disambiguated by person id** — 2 players shared a display name; a numeric suffix was added. Grouping by name alone would have merged different people: 'Harmeet Singh' is two separate players in this dataset
- **player dimension keyed by person id** — 809 players built from Cricsheet's registry; 3 appear under more than one display name (e.g. 'Navdeep Saini' / 'NA Saini', 'S Arora' / 'Salil Arora')

## Deliveries

- **duplicates removed on (match_id, innings_no, delivery_seq)** — 0 removed. Position within the innings is the natural key; neither (over, ball) nor the batter/bowler pair is unique because illegal deliveries repeat the previous ball number
- **legal-delivery and ball-faced rules** — a delivery is legal unless it is a wide or a no-ball (byes/leg-byes are legal); a batter faces every delivery except a wide, so a no-ball counts as a ball faced
- **bowler runs conceded** — runs off the bat + wides + no-balls; byes and leg-byes are not charged to the bowler
- **dismissal rules split for batting and bowling** — 6 wicket kinds are credited to the bowler (run outs excluded); 14,686 deliveries are batter dismissals, 13,482 are bowler-credited wickets
- **retirements handled explicitly** — 19 'retired hurt' events do NOT count as dismissals; 6 'retired out' events do
- **invalid deliveries dropped** — 0 rows failed validation (runs total != batter + extras, negative runs, over outside 1-20, or unparseable ball number)
- **player names resolved to stable person ids** — Cricsheet's per-match registry maps each display name to a person id, which resolves name inconsistencies without guessing. every batter, bowler, non-striker and dismissed player resolved to a person id
- **umpire review and replacement metadata not carried forward** — the raw feed also carries DRS `review` and `replacements` blocks; neither is used by any required metric, so they are left in the raw layer only

## Validation counters

| Check | Count |
| --- | --- |
| `cities_filled_from_venue` | 51 |
| `deliveries_with_multiple_wickets` | 0 |
| `deliveries_without_match_context` | 0 |
| `duplicate_deliveries_removed` | 0 |
| `invalid_deliveries_dropped` | 0 |
| `invalid_negative_runs` | 0 |
| `invalid_over_number` | 0 |
| `invalid_runs_total_mismatch` | 0 |
| `matches_curtailed_single_innings` | 6 |
| `matches_no_result` | 9 |
| `matches_season_label_disagrees_with_date` | 60 |
| `matches_tie` | 16 |
| `matches_unparseable_date` | 0 |
| `matches_with_absent_hurt_player` | 6 |
| `matches_with_miscounted_overs` | 8 |
| `matches_with_super_over` | 16 |
| `missing_ball_number` | 0 |
| `players_with_multiple_name_variants` | 3 |
| `retired_hurt_events` | 19 |
| `retired_out_events` | 6 |
| `squad_rows_missing_person_id` | 0 |
| `team_name_normalisations` | 607 |
| `unresolved_person_id_batter` | 0 |
| `unresolved_person_id_bowler` | 0 |
| `unresolved_person_id_non_striker` | 0 |
| `unresolved_person_id_player_out` | 0 |
| `venues_not_in_alias_map` | 0 |
| `winners_not_matching_either_team` | 0 |
