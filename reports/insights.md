# IPL Insights (2008-2026)

Business-style findings from every men's Indian Premier League match on record,
built from ball-by-ball data. Each finding is split into **what the data shows**
(observed, with numbers) and **what might explain it** (hypotheses that this
dataset does *not* prove).

Source: **Cricsheet** - <https://cricsheet.org/downloads/> (`ipl_male_json.zip`).
Dataset: **1,243 matches, 295,732 deliveries, 19 seasons (2008-2026)**.
Every number below is reproducible from `data/output/`; see
`reports/metric_definitions.md` for the formula behind each metric.

---

## Headline numbers

| Metric | Value |
|---|---|
| Matches | 1,243 |
| Deliveries | 295,732 (175 in super overs) |
| Runs scored | 401,738 |
| Seasons | 19 (2008-2026) |
| Franchises | 15 (from 19 on-record names) |
| Grounds | 36 (from 60 on-record spellings) |
| Players | 809 |
| No-results / ties / super-over matches | 9 / 16 / 16 |
| Highest team total | 287 (Sunrisers Hyderabad, 2024) |

---

## 1. Scoring has risen steeply

**Observed**
- Average first-innings score climbed from **150.26 (2009)** to **193.03 (2026)**.
- Sixes per season rose from **623 (2008)** to **1,426 (2026)**.
- The three highest team totals are all recent and all Sunrisers Hyderabad:
  **287 (2024)**, **286 (2025)**, **278 (2025)**.

**Possible explanations (not proven here)**
- Flatter pitches, shorter boundaries, better bats, and more aggressive batting
  plans. The **Impact Player rule** (2023+) is a popular candidate for the recent
  jump, but the rule is not a column in this dataset, so its effect **cannot be
  isolated here**. What the data shows is the rise; the cause is a separate study.

---

## 2. Chasing wins more often than defending

**Observed**
- Teams batting first win **45.54%** (562 of 1,243 innings); teams chasing win
  **54.46%** (672 of 1,237 - six matches had only one innings bowled).

**Possible explanations (not proven here)**
- Dew making the ball harder to grip at night, a target making the required rate
  explicit, and better batting depth in modern squads. The split is a fact; which
  mechanism dominates needs conditions data this dataset does not carry.

---

## 3. Captains overwhelmingly choose to field, and it works

**Observed**
- Of 1,243 toss winners, **825 chose to field** and **418 chose to bat**.
- Toss winners who fielded went on to win **54.39%**; those who batted, **45.41%**.

**Possible explanations (not proven here)**
- This is consistent with the chasing advantage in finding 2 - but it is a
  correlation, not proof that winning the toss causes the win.

---

## 4. Matches are decided at the death; the middle overs are the quiet phase

**Observed**

| Phase | Overs | Run rate | Dot % | Balls per wicket | Share of runs |
|---|---|---|---|---|---|
| Powerplay | 1-6 | 8.09 | 46.29 | 26.35 | 29.94% |
| Middle | 7-15 | 7.95 | 31.76 | 24.57 | 43.42% |
| Death | 16-20 | 10.06 | 28.45 | 13.51 | 26.64% |

- The death overs score **~2.1 runs per over faster** than the middle overs and
  take a wicket **nearly twice as often** (13.51 vs 24.57 balls per wicket).

**Possible explanations (not proven here)**
- Only two fielders outside the circle in the powerplay pushes scoring early; the
  middle overs have the field spread and a hard ball; the death overs trade
  wickets for boundaries. Tactical, but the data only establishes the pattern.

---

## 5. Two batting archetypes: boundary power vs accumulation

**Observed**
- The quickest scorers (500+ balls faced) are power hitters: **TH David 177.08**,
  **PD Salt 174.48**, **AD Russell 174.18**.
- Most sixes: **CH Gayle 357**, **RG Sharma 324**, **V Kohli 317**.
- The leading run scorer, **V Kohli (9,336 at 40.42 average, 134.80 SR)**, scores
  below the six-hitting leaders - volume and explosiveness are different skills.

**Possible explanations (not proven here)**
- Batting role (opener vs finisher) and team role shape these profiles. The
  boundary-vs-dot scatter in `visualizations/batting_boundary_vs_dot.png` shows
  the trade-off sits on a continuum rather than in two neat groups.

---

## 6. Wickets and economy are different currencies

**Observed**
- Most wickets: **YS Chahal 233**, **B Kumar 226**, **SP Narine 207**.
- Best economy (500+ balls): **A Kumble 6.58**, **M Muralitharan 6.68**,
  **SP Narine 6.79** - Narine appears on both lists.

**Possible explanations (not proven here)**
- Phase usage (powerplay vs death) and home conditions affect both. The dataset
  supports the observation, not the reason a given bowler was used where.

---

## 7. Franchise strength and single-player dependency

**Observed**
- Best win records: **Gujarat Titans 61.04%** (77 matches), **Chennai Super Kings
  55.85%**, **Mumbai Indians 53.95%**. Lowest: **Pune Warriors 26.67%**.
- Most dependent teams on one scorer: **Gujarat Titans** (Shubman Gill =
  **24.36%** of team runs) and **Royal Challengers Bengaluru** (V Kohli,
  **21.21%**).

**Possible explanations (not proven here)**
- Gujarat Titans' high win rate rests on a much smaller sample (77 matches) than
  CSK's (266); a small sample can flatter a record. Dependency is likely a mix of
  squad design and one player's longevity - not a claim that dependency causes
  results.

---

## 8. Venues shape the game

**Observed**
- Highest-scoring ground: **Himachal Pradesh CA Stadium** (average first innings
  **191.21**, index 1.159, classified *Batting-friendly*).
- Lowest among regular grounds: **MA Chidambaram Stadium** (165.56 average first
  innings, classified *Bowling-friendly*).
- Best grounds for chasing: **Saurashtra CA Stadium 70.0%** (10 matches),
  **Sawai Mansingh Stadium 64.71%** (68 matches). Worst: **HPCA 38.89%**.

**Possible explanations (not proven here)**
- Pitch type, boundary dimensions and altitude (Dharamsala) plausibly explain the
  spread. Classification here is **relative to this dataset** (terciles of a
  0.6/0.4 score-and-run-rate index), not an absolute label.

---

## 9. Genuine all-rounders are rare

**Observed**
- Only **11 players** have both **1,000+ runs and 50+ wickets**, led by
  **SR Watson** (3,874 runs, 92 wickets), **RA Jadeja** (3,526 runs, 180 wickets)
  and **SP Narine** (1,820 runs, 207 wickets).

**Possible explanations (not proven here)**
- Specialisation and workload mean most players are picked for one skill; the
  short list reflects that, not a judgement on the players omitted.

---

## Methodology and caveats

- **Win percentage** uses `wins / decided`, where decided = matches - no-results.
  Ties are credited to their super-over winner and shown in a stricter
  `win_pct_excl_ties` as well. See `reports/metric_definitions.md`.
- **Super overs** are excluded from every distribution (175 deliveries) and kept
  in a separate, flagged form, because a one-over innings is not comparable.
- **Curtailed matches**: 6 matches had only one innings bowled, so the chasing
  denominator (1,237) is smaller than the batting-first denominator (1,243).
- **Data-quality flags carried from source**: 8 matches are flagged
  `miscounted_overs` upstream; 2 innings were abandoned inside three overs (the
  reason the lowest innings total is 2).
- **No machine learning and no forecasts.** Every number describes what happened.
- **No causal claims.** Where a cause is suggested it is labelled as a hypothesis
  and the missing variable is named.
- **Venue labels are relative.** The canonical classification comes from
  `src/venue_analysis.py`. The SQL reproduction in `sql/venue_queries.sql` uses
  the same index but splits terciles with `NTILE(3)`, so a borderline ground can
  carry a different label - treat the **index value** as authoritative and the
  label as indicative.
