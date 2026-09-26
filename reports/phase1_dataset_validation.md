# Phase 1 - Dataset Validation Report
_Generated: 2026-09-26 15:16 UTC_
_Source: `https://cricsheet.org/downloads/ipl_male_json.zip`_
This report describes the **raw** data exactly as downloaded. No cleaning has been applied. It is the evidence base for the Phase 2 cleaning rules.

## 1. Files
| Metric | Value |
| --- | --- |
| JSON match files | 1,243 |
| Unreadable / parse errors | 0 |
| Cricsheet advertised count | 1243 |

## 2. Coverage
| Metric | Value |
| --- | --- |
| First match date | 2008-04-18 |
| Last match date | 2026-05-31 |
| Distinct seasons | 19 |
| Distinct teams (as named on record) | 19 |
| Distinct venues | 60 |
| Distinct cities (incl. not recorded) | 38 |
| Total deliveries (ball-by-ball rows) | 295,732 |

### Matches per season
| Season | Matches |
| --- | --- |
| 2008 | 58 |
| 2009 | 57 |
| 2010 | 60 |
| 2011 | 73 |
| 2012 | 74 |
| 2013 | 76 |
| 2014 | 60 |
| 2015 | 59 |
| 2016 | 60 |
| 2017 | 59 |
| 2018 | 60 |
| 2019 | 60 |
| 2020 | 60 |
| 2021 | 60 |
| 2022 | 74 |
| 2023 | 74 |
| 2024 | 71 |
| 2025 | 74 |
| 2026 | 74 |

## 3. Field completeness (missing values found)
| Field | Matches missing |
| --- | --- |
| info.outcome.winner | 25 |
| info.player_of_match | 9 |
| info.city | 51 |

## 4. Structural checks
| Check | Matches |
| --- | --- |
| Exactly 2 innings | 1221 |
| More than 2 innings (super over present) | 16 |
| No innings or no deliveries at all | 0 |
| Only one innings bowled (curtailed match) | 6 |
| No winner and not a tie (no result) | 9 |
| Tied (winner decided by super over) | 16 |

### Innings-count distribution
| Innings | Matches |
| --- | --- |
| 1 innings | 6 |
| 2 innings | 1221 |
| 4 innings | 15 |
| 6 innings | 1 |

## 5. Delivery-level detail
- Deliveries where `batter + extras != total`: **0**

### Dismissal kinds
| Wicket kind | Count |
| --- | --- |
| caught | 9321 |
| bowled | 2460 |
| run out | 1194 |
| lbw | 883 |
| caught and bowled | 410 |
| stumped | 388 |
| hit wicket | 20 |
| retired hurt | 19 |
| retired out | 6 |
| obstructing the field | 4 |

### Extras kinds
| Extra kind | Count |
| --- | --- |
| wides | 9876 |
| legbyes | 4406 |
| noballs | 1226 |
| byes | 745 |
| penalty | 2 |

## 6. Top venues by matches
| Venue | Matches |
| --- | --- |
| Eden Gardens | 77 |
| Wankhede Stadium | 73 |
| M Chinnaswamy Stadium | 65 |
| Feroz Shah Kotla | 60 |
| Wankhede Stadium, Mumbai | 59 |
| Rajiv Gandhi International Stadium, Uppal | 49 |
| MA Chidambaram Stadium, Chepauk | 48 |
| Sawai Mansingh Stadium | 47 |
| Dubai International Cricket Stadium | 46 |
| MA Chidambaram Stadium, Chepauk, Chennai | 41 |
| Narendra Modi Stadium, Ahmedabad | 41 |
| Punjab Cricket Association Stadium, Mohali | 35 |
| Arun Jaitley Stadium, Delhi | 30 |
| Eden Gardens, Kolkata | 30 |
| Sheikh Zayed Stadium | 29 |

## 7. Notes for Phase 2
- Dismissal kinds drive two separate rules: batter dismissals (batting average) vs bowler-credited wickets.
- Extras show which columns the cleaning layer must handle; wides and no-balls must be excluded from legal deliveries and balls faced.
- Matches with more than 2 innings carry super overs and will be flagged.
- Matches with no winner are no-results and must be excluded from any win-percentage denominator.
- Curtailed matches (1 innings) and the 51 matches without `info.city` are retained but excluded where they would corrupt an average.
- Venue names repeat with suffixes and historical renames (see section 6); Phase 2 applies an explicit alias map, keeping the raw value intact.
