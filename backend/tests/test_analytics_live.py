"""Opt-in independent comparisons against preserved real artifacts; no writes."""
import csv
import os
import unittest
from collections import defaultdict
from fastapi.testclient import TestClient
from backend.app.main import create_app
from backend.app.settings import PROJECT_ROOT


@unittest.skipUnless(os.environ.get("CRICKET_RUN_LIVE_DB_TESTS")=="1","Live analytics integration not opted in.")
class LiveAnalyticsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client=TestClient(create_app()); cls.client.__enter__()
        cls.addClassCleanup(cls.client.__exit__,None,None,None)

    def rows(self,name):
        with (PROJECT_ROOT/name).open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))

    def test_overview_matches_real_totals_seasons_and_phases(self):
        response=self.client.get('/api/v1/overview');self.assertEqual(response.status_code,200)
        result=response.json()['data'];matches=self.rows('data/processed/cleaned_matches.csv')
        self.assertEqual(result['totals']['matches']['value'],len(matches))
        self.assertEqual(result['totals']['venues']['value'],len({r['venue'] for r in matches}))
        self.assertEqual(result['totals']['players_in_squads']['value'],len({r['person_id'] for r in self.rows('data/processed/cleaned_squads.csv')}))
        phases=self.rows('data/output/phase_summary.csv')
        self.assertEqual(result['totals']['regulation_runs']['value'],sum(int(r['runs']) for r in phases))
        expected={r['phase'].lower():r for r in phases}
        for row in result['phases']:
            self.assertEqual(row['runs']['value'],int(expected[row['phase']]['runs']))
            self.assertEqual(row['run_rate']['value'],float(expected[row['phase']]['run_rate']))
        self.assertEqual(sum(r['matches']['value'] for r in result['seasons']),len(matches))
        season_runs=defaultdict(int);season_balls=defaultdict(int);season_matches=defaultdict(int)
        for match in matches:season_matches[int(match['season'])]+=1
        with (PROJECT_ROOT/'data/processed/deliveries_enriched.csv').open(encoding='utf-8-sig',newline='') as f:
            for delivery in csv.DictReader(f):
                if delivery['is_super_over_innings']=='True':continue
                season=int(delivery['season'])
                season_runs[season]+=int(delivery['runs_total'])
                season_balls[season]+=int(delivery['is_legal_delivery']=='True')
        for row in result['seasons']:
            season=row['season']
            self.assertEqual(row['matches']['value'],season_matches[season])
            self.assertEqual(row['regulation_runs']['value'],season_runs[season])
            self.assertEqual(row['pooled_run_rate']['value'],round(6*season_runs[season]/season_balls[season],2))

    def test_batting_and_bowling_counts_and_qualified_rates_match_saved_metrics(self):
        for endpoint,file,name_key,counts,rates in (
            ('batting','batting_summary.csv','batter',('runs','balls_faced','dismissals','innings','fours','sixes'),('average','strike_rate')),
            ('bowling','bowling_summary.csv','bowler',('wickets','runs_conceded','innings'),('average','strike_rate','economy'))):
            response=self.client.get('/api/v1/'+endpoint,params={'page_size':100})
            self.assertEqual(response.status_code,200,endpoint)
            qualifications={q['metric_id']:q['minimum'] for q in response.json()['meta']['qualification']}
            expected={r['player_id']:r for r in self.rows('data/output/'+file)}
            result=response.json()['data'];self.assertEqual(result['pagination']['total_items'],len(expected))
            for row in result['items']:
                for metric in row['metrics'].values():
                    if metric['sample']['minimum']:
                        self.assertEqual(qualifications[metric['metric_id']],metric['sample']['minimum'])
                original=expected[row['player']['person_id']]
                self.assertEqual(row['player']['name'],original[name_key])
                self.assertEqual(row['metrics']['matches_played']['value'],int(original['matches']))
                for metric in counts:self.assertEqual(row['metrics'][metric]['value'],int(original[metric]))
                if endpoint=='bowling':self.assertEqual(row['metrics']['legal_balls']['value'],int(original['balls']))
                for metric in rates:
                    value=row['metrics'][metric]
                    if value['status']=='available':self.assertAlmostEqual(value['value'],float(original[metric]),places=2)
                    else:self.assertIsNone(value['value'])
                extra_rates = (('boundary_run_pct','boundary_pct'),('batter_dot_pct','dot_pct')) if endpoint=='batting' else (('team_scoreless_dot_pct','dot_pct'),)
                for metric,legacy in extra_rates:
                    value=row['metrics'][metric]
                    if value['status']=='available':self.assertAlmostEqual(value['value'],float(original[legacy]),places=2)
                    else:self.assertIsNone(value['value'])

    def test_combined_filters_reconcile_independently_grouped_real_deliveries(self):
        # Select a real observed season; derive it from source rather than hardcoding metrics.
        matches=self.rows('data/processed/cleaned_matches.csv');season=max(int(r['season']) for r in matches)
        row=self.client.get('/api/v1/matches',params={'season':season,'page_size':1}).json()['data']['items'][0]
        team_id=row['team1']['team_id'];team_name=row['team1']['name'];phase='Death'
        params={'season':season,'represented_team_id':team_id,'phase':'death','innings_no':2,'page_size':100}
        batting=self.client.get('/api/v1/batting',params=params);bowling=self.client.get('/api/v1/bowling',params=params)
        self.assertEqual(batting.status_code,200);self.assertEqual(bowling.status_code,200)
        expected_bat=defaultdict(int);expected_out=defaultdict(int);expected_bowl=defaultdict(int)
        with (PROJECT_ROOT/'data/processed/deliveries_enriched.csv').open(encoding='utf-8-sig',newline='') as f:
            for delivery in csv.DictReader(f):
                if int(delivery['season'])!=season or delivery['is_super_over_innings']=='True' or delivery['phase']!=phase or int(delivery['innings_no'])!=2:continue
                if delivery['batting_team']==team_name:
                    expected_bat[delivery['batter_id']]+=int(delivery['runs_off_bat'])
                    if delivery['is_batter_dismissal']=='True':expected_out[delivery['player_out_id']]+=1
                if delivery['bowling_team']==team_name:expected_bowl[delivery['bowler_id']]+=int(delivery['is_bowler_wicket']=='True')
        for player in batting.json()['data']['items']:
            person=player['player']['person_id'];self.assertEqual(player['metrics']['runs']['value'],expected_bat[person])
            self.assertEqual(player['metrics']['dismissals']['value'],expected_out[person])
            self.assertEqual(player['metrics']['strike_rate']['status'],'withheld')
        for player in bowling.json()['data']['items']:
            self.assertEqual(player['metrics']['wickets']['value'],expected_bowl[player['player']['person_id']])

    def test_empty_filters_invalid_queries_and_phase_sort_block(self):
        for route in ('overview','batting','bowling'):
            response=self.client.get('/api/v1/'+route,params={'season':9999})
            self.assertEqual(response.status_code,200)
            if route=='overview':self.assertEqual(response.json()['data']['totals']['matches']['value'],0)
            else:self.assertEqual(response.json()['data']['items'],[])
        response=self.client.get('/api/v1/batting?phase=death&sort=strike_rate')
        self.assertEqual(response.status_code,422);self.assertEqual(response.json()['error']['code'],'METRIC_UNAVAILABLE')
        self.assertEqual(self.client.get('/api/v1/bowling?min_legal_balls=499').status_code,422)
