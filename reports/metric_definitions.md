# Metric Definitions

Every derived metric in this project, with its formula, the reason it is used, and an example of how to read it. This file is generated from `src/metric_definitions.py`, so it cannot drift from the code.

_Rule: no derived number is reported anywhere in this project without an entry here._


## Batting

### Batting average

- **Where:** `batting_summary.average` (from `src/batting_analysis.py`)
- **Formula:** `runs / dismissals`
- **Why this formula:** Measures runs per completed innings, so it rewards batters who last. Dividing by dismissals (not innings) is what makes not-out innings count in the batter's favour.
- **Example interpretation:** 500 runs from 20 dismissals = 25.0. A batter with 500 runs in 25 innings but only 10 dismissals averages 50.0 - they were unbeaten half the time.

### Strike rate

- **Where:** `batting_summary.strike_rate` (from `src/batting_analysis.py`)
- **Formula:** `runs / balls faced x 100`
- **Why this formula:** Measures scoring speed, which decides T20 matches as much as volume does. A high average with a low strike rate can be a net negative in a 20-over game.
- **Example interpretation:** 60 runs from 40 balls = 150.0. Anything above roughly 140 in this dataset is above the league norm.

### Balls faced

- **Where:** `batting_summary.balls_faced` (from `src/data_cleaning.py`)
- **Formula:** `count of deliveries where is_ball_faced is true`
- **Why this formula:** Wides are excluded because the batter never received a legal ball. No-balls ARE counted: the batter can score and be dismissed off one, so it is a real ball faced. Getting this wrong inflates strike rate.
- **Example interpretation:** A batter on 10 off 6 who then faces a wide still shows 6 balls faced; the wide is charged to the bowler instead.

### Boundary percentage

- **Where:** `batting_summary.boundary_pct` (from `src/batting_analysis.py`)
- **Formula:** `(fours x 4 + sixes x 6) / runs x 100`
- **Why this formula:** Separates batters who accumulate in singles from those who score in boundaries. Two batters on the same strike rate can have very different risk profiles.
- **Example interpretation:** 40 runs from 6 fours and 2 sixes = 36/40 = 90% of runs in boundaries; the same 40 from 30 singles and a four = 10%.

### Dot ball percentage (batter)

- **Where:** `batting_summary.dot_pct` (from `src/feature_engineering.py`)
- **Formula:** `balls faced with no run off the bat / balls faced x 100`
- **Why this formula:** Measures how often a batter consumes a delivery without scoring. This is the batter's view - a ball that went for byes is a dot for the batter but not for the bowler, which is why the two percentages differ.
- **Example interpretation:** 15 dots from 40 balls faced = 37.5%. High dot% plus low strike rate is a genuine problem in the middle overs.

### Fifties, hundreds, ducks, highest score

- **Where:** `batting_summary.fifties / hundreds / ducks / highest_score` (from `src/batting_analysis.py`)
- **Formula:** `per-innings counts: 50-99 runs, 100+ runs, 0 runs while dismissed, and the maximum innings score`
- **Why this formula:** Averages hide distribution. Milestones show match-winning capacity; ducks show how often a batter fails outright.
- **Example interpretation:** A batter averaging 35 with 8 fifties and 12 ducks is far more volatile than one averaging 35 with 2 fifties and 3 ducks.


## Bowling

### Economy rate

- **Where:** `bowling_summary.economy` (from `src/bowling_analysis.py`)
- **Formula:** `runs conceded / legal balls x 6`
- **Why this formula:** Runs per over. Wides and no-balls are charged to the bowler AND excluded from the legal ball count, so a wayward over costs twice.
- **Example interpretation:** 24 runs off 4 overs = 6.00, which is exceptional in this dataset where the league economy is around 8.

### Bowling average

- **Where:** `bowling_summary.average` (from `src/bowling_analysis.py`)
- **Formula:** `runs conceded / wickets`
- **Why this formula:** The cost of each wicket taken. Pairs with economy: a bowler can be economical but rarely wicket-taking, or expensive but a strike bowler.
- **Example interpretation:** 150 runs conceded for 10 wickets = 15.0 runs per wicket.

### Bowling strike rate

- **Where:** `bowling_summary.strike_rate` (from `src/bowling_analysis.py`)
- **Formula:** `legal balls / wickets`
- **Why this formula:** How many balls a bowler needs per wicket. In T20 the best bowlers take a wicket roughly every 15-20 balls.
- **Example interpretation:** 120 balls for 8 wickets = 15.0 balls per wicket.

### Runs conceded

- **Where:** `bowling_summary.runs_conceded` (from `src/data_cleaning.py`)
- **Formula:** `runs off the bat + wides + no-balls`
- **Why this formula:** Byes and leg-byes are excluded because they are not the bowler's fault. Charging them to the bowler would understate economy.
- **Example interpretation:** A delivery going for 1 bye adds to the team's total and the batter's ball faced, but adds 0 to the bowler's figures.

### Maidens

- **Where:** `bowling_summary.maidens` (from `src/analysis_base.py`)
- **Formula:** `count of complete overs (6 legal balls) conceding 0 runs`
- **Why this formula:** Rare in T20 but the clearest signal of a dominant over. It is derived rather than supplied - Cricsheet does not provide it.
- **Example interpretation:** 361 maidens exist across 1,243 matches, roughly one every three and a half matches.


## Team

### Win percentage

- **Where:** `team_summary.win_pct` (from `src/team_analysis.py`)
- **Formula:** `wins / decided matches x 100, where decided = matches - no results`
- **Why this formula:** Dividing by total matches would punish teams for rain. No-results are excluded entirely because they are not losses.
- **Example interpretation:** 60 wins from 100 matches with 5 no-results = 60/95 = 63.16%.

### Win percentage excluding ties

- **Where:** `team_summary.win_pct_excl_ties` (from `src/team_analysis.py`)
- **Formula:** `wins / (decided - ties) x 100`
- **Why this formula:** Tied matches are credited to the super-over winner, so they count as wins in win_pct. This stricter version removes them from the denominator, which matters because super-over outcomes are close to a coin toss and can flatter a record.
- **Example interpretation:** 60 wins from 95 decided with 3 ties = 60/92 = 65.22%.

### Average score, highest and lowest score

- **Where:** `team_summary.avg_score / highest_score / lowest_score` (from `src/team_analysis.py`)
- **Formula:** `mean, max and min of the team's innings totals`
- **Why this formula:** Lowest score deliberately ignores innings shorter than 10 overs, otherwise a rain-abandoned 2-run innings becomes a team's 'record'.
- **Example interpretation:** The dataset's lowest raw innings is 2 runs, scored in an abandoned no-result match, so it is excluded from records.

### Batting first vs chasing record

- **Where:** `team_batting_first_vs_chasing.csv` (from `src/team_analysis.py`)
- **Formula:** `metrics split by innings number: 1 = batting first, 2 = chasing`
- **Why this formula:** The two roles are genuinely different tasks - setting a total against defending one - and teams are often much better at one.
- **Example interpretation:** A team averaging 175 batting first but 150 chasing is likely better at setting totals than at pacing a chase.


## Venue

### Venue index and classification

- **Where:** `venue_classification.venue_index / classification` (from `src/venue_analysis.py`)
- **Formula:** `0.6 x (venue avg 1st-innings / league median) + 0.4 x (venue run rate / league median), then terciles`
- **Why this formula:** Classifies grounds from what actually happened there instead of reputation. Terciles make the labels relative to this dataset rather than fixed cut-offs that could drift.
- **Example interpretation:** An index of 1.06 sits in the top third and is labelled Batting-friendly; below the low cut-off is Bowling-friendly. Venues under 10 matches are left as 'Insufficient sample'.

### Chasing win percentage (venue)

- **Where:** `venue_summary.chasing_win_pct` (from `src/venue_analysis.py`)
- **Formula:** `wins batting second / decided matches at the venue x 100`
- **Why this formula:** Directly measures whether a ground favours defending or chasing, which is the most actionable venue insight for team selection.
- **Example interpretation:** Above 50% means chasing has historically been the better bet at that ground.


## Phase

### Phase run rate and phase share

- **Where:** `phase_summary.run_rate / share_of_runs_pct` (from `src/phase_analysis.py`)
- **Formula:** `runs / legal balls x 6 within each phase; share = phase runs / total runs x 100`
- **Why this formula:** Overs 1-6, 7-15 and 16-20 are played completely differently. Aggregating them hides the single most important tactical pattern in T20 cricket.
- **Example interpretation:** In this dataset the Death overs run at about 10 runs per over against roughly 8 in the Powerplay - a five-over difference of around 10 runs.


## Advanced

### Consistency score

- **Where:** `advanced_batting_metrics.consistency_score` (from `src/advanced_metrics.py`)
- **Formula:** `max(0, 1 - standard deviation of innings runs / mean innings runs)`
- **Why this formula:** The coefficient of variation inverted: 1.0 means every innings was identical, 0 means the innings varied as much as the average. It describes the SHAPE of a record, not its quality, so it is only reported after 10 innings and must be read next to the average.
- **Example interpretation:** A batter averaging 40 with an SD of 10 scores 0.75; one averaging 40 with an SD of 30 scores 0.25. Note a batter who always scores 8 also scores high on consistency.

### Run contribution percentage

- **Where:** `advanced_batting_metrics.run_contribution_pct` (from `src/advanced_metrics.py`)
- **Formula:** `player runs / team runs while the player was in the XI x 100`
- **Why this formula:** Shows how large a share of the team's scoring a player accounts for. The denominator uses team runs from the matches they were actually selected for, not the team's whole history.
- **Example interpretation:** 1,200 runs while their teams scored 8,000 = 15%. In a team of eleven that is well above an equal share of roughly 9%.

### Team dependency

- **Where:** `team_dependency.top_scorer_share_pct` (from `src/advanced_metrics.py`)
- **Formula:** `top scorer's runs / team total runs x 100`
- **Why this formula:** Quantifies how much a team relies on one batter. High dependency is a risk: if that player fails, the team usually loses.
- **Example interpretation:** A top scorer on 24% of team runs is carrying an unusually large share; an even spread would be closer to 9-12%.

### Season trend

- **Where:** `advanced_batting_metrics.strike_rate_trend_per_season` (from `src/advanced_metrics.py`)
- **Formula:** `slope of a straight line fitted across the player's per-season values (numpy.polyfit), so it reads as change per season`
- **Why this formula:** Separates a player who is improving from one whose career average is flattered by old seasons. It is a description of the past, not a prediction.
- **Example interpretation:** +2.5 means strike rate has been rising about 2.5 points per season. Only fitted when the player has 3+ seasons with 3+ innings.

### Phase contribution

- **Where:** `phase_contribution.*_share_pct` (from `src/advanced_metrics.py`)
- **Formula:** `runs scored in a phase / the player's total runs x 100`
- **Why this formula:** Reveals role: a top-order batter scores most runs in the Powerplay, a finisher in the Death overs. It is the profile behind the average.
- **Example interpretation:** 55% of runs in the Death overs with a strike rate above 180 describes a specialist finisher.


---

_Total documented metrics: 23._
