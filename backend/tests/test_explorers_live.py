"""Opt-in, independent real-artifact reconciliation for the approved extension."""
import csv
import os
import unittest
from collections import Counter, defaultdict

from fastapi.testclient import TestClient
from backend.app.main import create_app
from backend.app.settings import PROJECT_ROOT
from backend.app.services.policy import BLOCKED_METRICS, RELEASED_METRICS, methodology


def csv_rows(path):
    with (PROJECT_ROOT / path).open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def compact(row):
    # Recompute delivery conventions from preserved raw quantities, independently
    # of the API aggregators. The project stores the first recorded wicket event.
    legal = int(row["wides"]) == 0 and int(row["noballs"]) == 0
    faced = int(row["wides"]) == 0
    off_bat = int(row["runs_off_bat"])
    return {key: row[key] for key in ("match_id", "batting_team", "bowling_team", "batter_id", "non_striker_id", "player_out_id", "bowler_id", "phase")} | {
        "innings_no": int(row["innings_no"]), "super": row["is_super_over_innings"] == "True",
        "runs": off_bat, "total": int(row["runs_total"]), "balls": int(legal), "faced": int(faced),
        "conceded": off_bat+int(row["wides"])+int(row["noballs"]),
        "dismissals": int(row["is_wicket"] == "True" and row["wicket_kind"] not in {"retired hurt", "retired not out"}),
        "wickets": int(row["is_wicket"] == "True" and row["wicket_kind"] in {"bowled", "caught", "lbw", "stumped", "hit wicket", "caught and bowled"}),
        "fours": int(row["is_boundary_4"] == "True"), "sixes": int(row["is_boundary_6"] == "True"),
        "bat_dots": int(faced and off_bat == 0), "bowl_dots": int(legal and int(row["runs_total"]) == 0),
    }


@unittest.skipUnless(os.environ.get("CRICKET_RUN_LIVE_DB_TESTS") == "1", "Live explorer integration not opted in.")
class LiveExplorerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(create_app())
        cls.client.__enter__()
        cls.addClassCleanup(cls.client.__exit__, None, None, None)
        cls.definitions = {definition.metric_id: definition for definition in methodology().definitions}
        cls.matches = {r["match_id"]: r for r in csv_rows("data/processed/cleaned_matches.csv")}
        cls.people = {r["person_id"]: r for r in csv_rows("data/processed/players.csv")}
        cls.squads = list(csv_rows("data/processed/cleaned_squads.csv"))
        batter = max(csv_rows("data/output/batting_summary.csv"), key=lambda r: int(r["runs"]))["player_id"]
        bowler = max(csv_rows("data/output/bowling_summary.csv"), key=lambda r: int(r["wickets"]))["player_id"]
        cls.chosen = [batter, bowler]
        cls.player_facts, cls.innings = [], {}
        cls.edges = {}
        for raw in csv_rows("data/processed/deliveries_enriched.csv"):
            row = compact(raw)
            key = (row["match_id"], row["innings_no"], row["super"])
            innings = cls.innings.setdefault(key, {"batting_team": row["batting_team"], "bowling_team": row["bowling_team"],
                "runs": 0, "balls": 0, "dismissals": 0, "wickets": 0, "phases": defaultdict(Counter)})
            for dest, src in (("runs", "total"), ("balls", "balls"), ("dismissals", "dismissals"), ("wickets", "wickets")):
                innings[dest] += row[src]
                innings["phases"][row["phase"]][dest] += row[src]
            if any(person in cls.chosen for person in (row["batter_id"], row["non_striker_id"], row["player_out_id"], row["bowler_id"])):
                cls.player_facts.append(row)
            if row["super"]: cls.edges.setdefault("super_over", row["match_id"])
            if raw["wicket_kind"] in {"retired hurt", "retired not out"}: cls.edges.setdefault("non_dismissal", row["match_id"])
            if row["player_out_id"] and row["player_out_id"] == row["non_striker_id"] and row["dismissals"]:
                cls.edges.setdefault("non_striker_out", row["match_id"])
            if not row["balls"]: cls.edges.setdefault("illegal_delivery", row["match_id"])
        cls.filters = cls.client.get("/api/v1/filters").json()["data"]
        cls.team_ids = {r["name"]: r["team_id"] for r in cls.filters["teams"]}
        cls.venue_ids = {r["name"]: r["venue_id"] for r in cls.filters["venues"]}

    def get(self, path, params=None):
        response = self.client.get("/api/v1"+path, params=params)
        self.assertEqual(response.status_code, 200, f"{path}: {response.json().get('error')}")
        body = response.json()
        self.assertTrue(all(source["verification"] == "database_read" for source in body["meta"]["sources"]))
        self.assert_safe(body["data"])
        return body

    def assert_safe(self, value):
        if isinstance(value, dict):
            if "metric_id" in value and "status" in value:
                self.assertEqual(value["unit"], self.definitions[value["metric_id"]].unit)
                if value["metric_id"] in BLOCKED_METRICS:
                    self.assertEqual(value["status"], "withheld")
                if value["status"] != "available": self.assertIsNone(value["value"])
                if value["status"] == "withheld":
                    self.assertIsNone(value["numerator"]); self.assertIsNone(value["denominator"])
                else: self.assertIn(value["metric_id"], RELEASED_METRICS)
            for child in value.values(): self.assert_safe(child)
        elif isinstance(value, list):
            for child in value: self.assert_safe(child)

    def rate(self, metric, numerator, denominator, minimum, sample, scale=1, blocked=False):
        status = "withheld" if blocked else "undefined" if not denominator else "insufficient_sample" if sample < minimum else "available"
        self.assertEqual(metric["status"], status)
        self.assertEqual(metric["sample"]["count"], sample)
        self.assertEqual(metric["value"], round(scale*numerator/denominator, 2) if status == "available" else None)
        self.assertEqual(metric["numerator"], None if blocked else numerator)
        self.assertEqual(metric["denominator"], None if blocked else denominator)

    def expected_player(self, person, match_ids=None, phases=None, innings_no=None, represented=None, opponent=None):
        allowed = {r["match_id"]: r["team"] for r in self.squads if r["person_id"] == person
            and (match_ids is None or r["match_id"] in match_ids) and (represented is None or r["team"] == represented)
            and (opponent is None or opponent in {self.matches[r["match_id"]]["team1"], self.matches[r["match_id"]]["team2"]} - {r["team"]})}
        stats = {"batting": defaultdict(Counter), "bowling": defaultdict(Counter)}
        appearances = {"batting": defaultdict(set), "bowling": defaultdict(set)}
        for row in self.player_facts:
            mid = row["match_id"]
            if row["super"] or mid not in allowed or phases and row["phase"].lower() not in phases or innings_no and row["innings_no"] not in innings_no: continue
            keys = [("total", ""), ("season", int(self.matches[mid]["season"])), ("phase", row["phase"].lower())]
            if row["batting_team"] == allowed[mid] and person in {row["batter_id"], row["non_striker_id"], row["player_out_id"]}:
                for key in keys:
                    appearances["batting"][key].add((mid, row["innings_no"]))
                    n = stats["batting"][key]
                    if row["batter_id"] == person:
                        for dest, src in (("runs", "runs"), ("balls_faced", "faced"), ("fours", "fours"), ("sixes", "sixes"), ("dots", "bat_dots")): n[dest] += row[src]
                    if row["player_out_id"] == person: n["dismissals"] += row["dismissals"]
            if row["bowling_team"] == allowed[mid] and row["bowler_id"] == person:
                for key in keys:
                    appearances["bowling"][key].add((mid, row["innings_no"]))
                    n = stats["bowling"][key]
                    for dest, src in (("legal_balls", "balls"), ("runs_conceded", "conceded"), ("wickets", "wickets"), ("dots", "bowl_dots")): n[dest] += row[src]
        for side in stats:
            stats[side][("total", "")]
            for key, n in stats[side].items():
                n["innings"] = len(appearances[side][key])
                n["matches_played"] = sum(1 for mid in allowed if key[0] != "season" or int(self.matches[mid]["season"]) == key[1])
        return stats

    def player_metrics(self, actual, expected, kind, phase=False, scorecard=False):
        fields = ("matches_played", "innings", "runs", "balls_faced", "dismissals", "fours", "sixes") if kind == "batting" else ("matches_played", "innings", "legal_balls", "runs_conceded", "wickets")
        for field in fields: self.assertEqual(actual[field]["value"], expected[field], field)
        if kind == "batting":
            balls, runs, outs = expected["balls_faced"], expected["runs"], expected["dismissals"]
            minimum = 1 if scorecard else 300 if phase else 500
            self.rate(actual["average"], runs, outs, 1 if scorecard else 30, outs)
            self.rate(actual["strike_rate"], runs, balls, minimum, balls, 100, blocked=phase)
            self.rate(actual["boundary_run_pct"], 4*expected["fours"]+6*expected["sixes"], runs, minimum, balls, 100)
            self.rate(actual["batter_dot_pct"], expected["dots"], balls, minimum, balls, 100)
        else:
            runs, balls, wickets = expected["runs_conceded"], expected["legal_balls"], expected["wickets"]
            self.rate(actual["economy"], runs, balls, 1 if scorecard else 500, balls, 6)
            self.rate(actual["average"], runs, wickets, 1 if scorecard else 30, wickets)
            self.rate(actual["strike_rate"], balls, wickets, 1 if scorecard else 30, wickets)
            self.rate(actual["team_scoreless_dot_pct"], expected["dots"], balls, 1 if scorecard else 500, balls, 100)

    def test_directory_search_variants_literal_wildcards_and_pagination(self):
        expected = {r["person_id"] for r in self.squads}
        observed = []
        for page in range(1, (len(expected)+99)//100+1):
            result = self.get("/players", {"page": page, "page_size": 100})["data"]
            self.assertEqual(result["pagination"]["total_items"], len(expected))
            observed.extend(result["items"])
        self.assertEqual({r["person_id"] for r in observed}, expected)
        self.assertEqual(len(observed), len(expected))
        for row in observed: self.assertEqual(row["name"], self.people[row["person_id"]]["player_name"])
        query = self.people[self.chosen[0]]["player_name"].lower()
        found = self.get("/players", {"q": "  "+query.upper()+"  "})["data"]["items"]
        self.assertIn(self.chosen[0], {r["person_id"] for r in found})
        for query in ("%", "_", "!"):
            expected_search = {pid for pid in expected if query in self.people[pid]["player_name"] or query in self.people[pid]["name_variants"]}
            result = self.get("/players", {"q": query, "page_size": 100})["data"]
            self.assertEqual(result["pagination"]["total_items"], len(expected_search))
            self.assertEqual({r["person_id"] for r in result["items"]}, expected_search)

    def test_career_season_phase_profiles_match_independent_raw_delivery_grouping(self):
        for person in self.chosen:
            result = self.get("/players/"+person)
            expected = self.expected_player(person)
            for side in ("batting", "bowling"):
                self.player_metrics(result["data"][side], expected[side][("total", "")], side)
                for bucket in ("season", "phase"):
                    rows = result["data"][side+"_by_"+bucket]
                    self.assertEqual({row[bucket] for row in rows}, {key[1] for key in expected[side] if key[0] == bucket})
                    for row in rows: self.player_metrics(row["metrics"], expected[side][(bucket, row[bucket])], side, phase=bucket == "phase")
            self.assertTrue(all(metric["status"] == "withheld" for metric in result["data"]["advanced"].values()))

    def test_combined_fixture_representation_opponent_phase_and_innings_filters(self):
        person = self.chosen[0]
        candidates = [row for row in self.player_facts if not row["super"] and person in {row["batter_id"], row["non_striker_id"], row["player_out_id"]}]
        row = max(candidates, key=lambda row: (self.matches[row["match_id"]]["match_date"], row["innings_no"]))
        match = self.matches[row["match_id"]]; team = row["batting_team"]
        opponent = next(name for name in (match["team1"], match["team2"]) if name != team)
        params = {"season": int(match["season"]), "team_id": self.team_ids[opponent], "venue_id": self.venue_ids[match["venue"]],
            "date_from": match["match_date"], "date_to": match["match_date"], "represented_team_id": self.team_ids[team],
            "opponent_id": self.team_ids[opponent], "phase": row["phase"].lower(), "innings_no": row["innings_no"]}
        result = self.get("/players/"+person, params)
        mids = {mid for mid, m in self.matches.items() if m["match_date"] == match["match_date"] and m["venue"] == match["venue"] and opponent in (m["team1"], m["team2"]) and int(m["season"]) == int(match["season"])}
        expected = self.expected_player(person, mids, [row["phase"].lower()], [row["innings_no"]], team, opponent)
        for side in ("batting", "bowling"): self.player_metrics(result["data"][side], expected[side][("total", "")], side, phase=True)
        self.assertEqual(result["meta"]["applied_filters"]["opponent_id"], params["opponent_id"])

    def test_comparison_order_known_empty_profiles_and_unknown_identities(self):
        ids = list(reversed(self.chosen))
        result = self.get("/players/compare", [("person_id", pid) for pid in ids]+[("season", 9999)])
        self.assertEqual([p["player"]["person_id"] for p in result["data"]["players"]], ids)
        for profile in result["data"]["players"]:
            self.assertEqual(profile["batting"]["matches_played"]["value"], 0)
            self.assertEqual(profile["batting"]["average"]["status"], "undefined")
            self.assertEqual(profile["batting_by_season"], [])
        season = max(int(match["season"]) for match in self.matches.values())
        comparison = self.get("/players/compare", [("person_id", pid) for pid in ids]+[("season", season)])
        mids = {mid for mid, match in self.matches.items() if int(match["season"]) == season}
        self.assertEqual([p["player"]["person_id"] for p in comparison["data"]["players"]], ids)
        for profile, person in zip(comparison["data"]["players"], ids):
            expected = self.expected_player(person, mids)
            for side in ("batting", "bowling"):
                self.player_metrics(profile[side], expected[side][("total", "")], side)
        self.assertEqual(self.client.get("/api/v1/players/zzzzzzzz").status_code, 404)
        self.assertEqual(self.client.get("/api/v1/players/compare", params=[("person_id", self.chosen[0]), ("person_id", "zzzzzzzz")]).status_code, 404)

    def team_expected(self, name, selected):
        fixtures = [m for m in selected.values() if name in (m["team1"], m["team2"])]
        n = Counter(matches=len(fixtures))
        for match in fixtures:
            n["wins"] += match["winner"] == name
            n["losses"] += bool(match["winner"]) and match["winner"] != name
            n["ties"] += match["is_tie"] == "True"
            n["no_results"] += match["is_no_result"] == "True"
            n["unresolved_ties"] += match["is_tie"] == "True" and not match["winner"]
            n["decided_matches"] += bool(match["winner"])
        for (mid, _, super_over), innings in self.innings.items():
            if mid in selected and not super_over and innings["batting_team"] == name:
                n["regulation_runs"] += innings["runs"]; n["legal_balls"] += innings["balls"]
        return n

    def assert_team(self, actual, expected):
        for field in ("matches", "wins", "losses", "ties", "no_results", "unresolved_ties", "decided_matches", "regulation_runs", "legal_balls"):
            self.assertEqual(actual[field]["value"], expected[field], field)
        self.rate(actual["pooled_run_rate"], expected["regulation_runs"], expected["legal_balls"], 0, expected["legal_balls"], 6)
        self.assertEqual(actual["win_pct"]["status"], "withheld")

    def assert_phases(self, actual, selected, *, team=None, side="batting_team", venue=None):
        expected = defaultdict(Counter)
        mids = {mid for mid, match in selected.items() if venue is None or match["venue"] == venue}
        for (mid, _, so), inning in self.innings.items():
            if mid not in mids or so or team is not None and inning[side] != team: continue
            for phase, totals in inning["phases"].items(): expected[phase.lower()].update(totals)
        self.assertEqual({row["phase"] for row in actual}, set(expected))
        for row in actual:
            n = expected[row["phase"]]
            for field, source in (("runs", "runs"), ("legal_balls", "balls"), ("bowler_wickets", "wickets"), ("batter_dismissals", "dismissals")):
                self.assertEqual(row[field]["value"], n[source])
            self.rate(row["run_rate"], n["runs"], n["balls"], 10 if venue else 0, len(mids) if venue else n["balls"], 6)

    def test_franchise_counts_and_season_profiles_include_ties_and_no_results_correctly(self):
        rows = self.get("/teams", {"page_size": 100})["data"]["items"]
        self.assertEqual({r["team"]["name"] for r in rows}, set(self.team_ids))
        for row in rows: self.assert_team(row["metrics"], self.team_expected(row["team"]["name"], self.matches))
        row = max(rows, key=lambda row: row["metrics"]["matches"]["value"])
        profile = self.get("/teams/"+str(row["team"]["team_id"]))["data"]
        self.assert_team(profile["metrics"], self.team_expected(row["team"]["name"], self.matches))
        for season in profile["seasons"]:
            selected = {mid: match for mid, match in self.matches.items() if int(match["season"]) == season["season"]}
            self.assert_team(season["metrics"], self.team_expected(row["team"]["name"], selected))
        for role in profile["roles"]:
            innings_no = 1 if role["role"] == "batting_first" else 2
            expected = {mid for (mid, no, so), inning in self.innings.items() if not so and no == innings_no and inning["batting_team"] == row["team"]["name"]}
            self.assertEqual(role["matches"]["value"], len(expected))
        for side in ("batting", "bowling"):
            self.assert_phases(profile["phases"][side], self.matches, team=row["team"]["name"], side=side+"_team")
        match = max((m for m in self.matches.values() if row["team"]["name"] in (m["team1"], m["team2"])), key=lambda m: m["match_date"])
        opponent = next(name for name in (match["team1"], match["team2"]) if name != row["team"]["name"])
        params = {"opponent_id": self.team_ids[opponent], "team_id": self.team_ids[opponent],
                  "season": int(match["season"]), "venue_id": self.venue_ids[match["venue"]],
                  "date_from": match["match_date"], "date_to": match["match_date"]}
        filtered = self.get("/teams/"+str(row["team"]["team_id"]), params)["data"]
        selected = {mid: m for mid, m in self.matches.items() if m["match_date"] == match["match_date"] and m["venue"] == match["venue"]
                    and int(m["season"]) == int(match["season"]) and opponent in (m["team1"], m["team2"])}
        self.assert_team(filtered["metrics"], self.team_expected(row["team"]["name"], selected))

    def assert_venue(self, actual, venue, selected):
        mids = {mid for mid, match in selected.items() if match["venue"] == venue}
        recorded = [(key, inning) for key, inning in self.innings.items() if key[0] in mids and not key[2]]
        first = [inning for key, inning in recorded if key[1] == 1]
        self.assertEqual(actual["matches"]["value"], len(mids))
        self.rate(actual["average_first_innings_score"], sum(i["runs"] for i in first), len(first), 10, len(mids))
        self.rate(actual["pooled_run_rate"], sum(i["runs"] for _, i in recorded), sum(i["balls"] for _, i in recorded), 10, len(mids), 6)

    def test_venue_counts_rates_season_trends_and_reference_withholding(self):
        collection = self.get("/venues", {"page_size": 100})["data"]
        for field, value in collection["reference"].items():
            if field not in {"reference_filters", "definition_version", "status"}: self.assertIsNone(value)
        for row in collection["items"]: self.assert_venue(row["metrics"], row["venue"]["name"], self.matches)
        row = max(collection["items"], key=lambda row: row["metrics"]["matches"]["value"])
        profile = self.get("/venues/"+str(row["venue"]["venue_id"]))["data"]
        self.assert_venue(profile["metrics"], row["venue"]["name"], self.matches)
        self.assert_phases(profile["phases"], self.matches, venue=row["venue"]["name"])
        for season in profile["seasons"]:
            selected = {mid: match for mid, match in self.matches.items() if int(match["season"]) == season["season"]}
            self.assert_venue(season["metrics"], row["venue"]["name"], selected)
        one = next(m for m in self.matches.values() if m["venue"] == row["venue"]["name"])
        narrow = self.get("/venues/"+str(row["venue"]["venue_id"]), {"date_from": one["match_date"], "date_to": one["match_date"]})["data"]
        self.assertEqual(narrow["metrics"]["pooled_run_rate"]["status"], "insufficient_sample")
        self.assertTrue(all(p["run_rate"]["status"] == "insufficient_sample" for p in narrow["phases"]))

    def test_match_detail_scorecards_super_overs_non_striker_dismissals_and_illegal_balls(self):
        chosen = set(self.edges.values())
        chosen.add(max(self.matches.values(), key=lambda match: match["match_date"])["match_id"])
        chosen.add(next(mid for mid, match in self.matches.items() if match["is_no_result"] == "True"))
        rows = defaultdict(list)
        for raw in csv_rows("data/processed/deliveries_enriched.csv"):
            if raw["match_id"] in chosen: rows[raw["match_id"]].append(compact(raw))
        for mid in chosen:
            response = self.get("/matches/"+mid)
            detail = response["data"]
            self.assertEqual(response["meta"]["applied_filters"]["super_overs"], "include")
            self.assertIsNone(detail["player_of_match"])
            self.assertEqual(detail["player_of_match_status"], "source_unavailable")
            expected_keys = {(no, so) for match_id, no, so in self.innings if match_id == mid}
            actual = detail["regulation_innings"] + detail["super_over_innings"]
            self.assertEqual({(i["innings_no"], i["is_super_over"]) for i in actual}, expected_keys)
            for inning in actual:
                expected = self.innings[(mid, inning["innings_no"], inning["is_super_over"])]
                self.assertEqual(inning["runs"]["value"], expected["runs"])
                self.assertEqual(inning["wickets"]["value"], expected["dismissals"])
                self.assertEqual(inning["legal_balls"]["value"], expected["balls"])
                self.assertEqual(inning["overs_display"], f"{expected['balls']//6}.{expected['balls']%6}")
                card_rows = [r for r in rows[mid] if r["innings_no"] == inning["innings_no"] and r["super"] == inning["is_super_over"]]
                for kind in ("batting", "bowling"):
                    people = ({pid for r in card_rows for pid in (r["batter_id"], r["non_striker_id"], r["player_out_id"]) if pid}
                              if kind == "batting" else {r["bowler_id"] for r in card_rows})
                    self.assertEqual({p["player"]["person_id"] for p in inning[kind]}, people)
                    for player in inning[kind]:
                        pid = player["player"]["person_id"]; numbers = Counter(matches_played=1, innings=1)
                        for r in card_rows:
                            if kind == "batting":
                                if r["batter_id"] == pid:
                                    for dest, src in (("runs", "runs"), ("balls_faced", "faced"), ("fours", "fours"), ("sixes", "sixes"), ("dots", "bat_dots")): numbers[dest] += r[src]
                                if r["player_out_id"] == pid: numbers["dismissals"] += r["dismissals"]
                            elif r["bowler_id"] == pid:
                                for dest, src in (("legal_balls", "balls"), ("runs_conceded", "conceded"), ("wickets", "wickets"), ("dots", "bowl_dots")): numbers[dest] += r[src]
                        self.player_metrics(player["metrics"], numbers, kind, scorecard=True)
                        self.assertTrue(all(m["definition_version"] == "match-scorecard-v1" for m in player["metrics"].values()))

    def test_empty_scopes_path_intersections_and_insights_provenance(self):
        for route in ("/players", "/teams", "/venues", "/insights"):
            self.assertEqual(self.get(route, {"season": 9999})["data"]["items"], [])
        venue_ids = list(self.venue_ids.values())
        profile = self.get("/venues/"+str(venue_ids[0]), {"venue_id": venue_ids[1]})["data"]
        self.assertEqual(profile["metrics"]["matches"]["value"], 0)
        self.assertEqual(profile["seasons"], [])
        self.assertEqual(profile["reference"]["reference_filters"]["venue_id"], [])
        team_id = next(iter(self.team_ids.values()))
        self.assertEqual(self.get("/teams/"+str(team_id), {"opponent_id": team_id})["data"]["metrics"]["matches"]["value"], 0)
        self.assertEqual(self.client.get("/api/v1/teams/"+str(max(self.team_ids.values())+1)).status_code, 404)
        self.assertEqual(self.client.get("/api/v1/venues/"+str(max(venue_ids)+1)).status_code, 404)
        self.assertEqual(self.client.get("/api/v1/matches/not-recorded").status_code, 404)
        season = max(int(match["season"]) for match in self.matches.values())
        result = self.get("/insights", {"season": season})
        self.assertTrue(result["data"]["items"])
        for insight in result["data"]["items"]:
            self.assertEqual(insight["scope"]["season"], [season])
            self.assertTrue(set(insight["metric_ids"]) <= RELEASED_METRICS)
            self.assertTrue(set(insight["metric_ids"]).isdisjoint(BLOCKED_METRICS))
            self.assertEqual(insight["kind"], "observed_finding")
            self.assertEqual(insight["source_ids"], ["analytics"])
