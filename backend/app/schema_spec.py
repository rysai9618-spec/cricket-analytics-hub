"""Required columns copied from the preserved sql/schema.sql; no DDL execution."""
REQUIRED_COLUMNS = {
    'dim_teams': frozenset(['team_id', 'team_name', 'is_defunct']),
    'dim_team_names': frozenset(['name_id', 'team_id', 'raw_name']),
    'dim_venues': frozenset(['venue_id', 'venue_name', 'city']),
    'dim_venue_names': frozenset(['name_id', 'venue_id', 'raw_name']),
    'dim_players': frozenset(['player_id', 'person_id', 'player_name', 'name_variants']),
    'fact_matches': frozenset(['match_id', 'season', 'match_date', 'venue_id', 'team1_id', 'team2_id', 'toss_winner_id', 'toss_decision', 'winner_id', 'result_type', 'margin_runs', 'margin_wickets', 'method', 'is_tie', 'is_no_result', 'has_super_over', 'overs_limit']),
    'fact_deliveries': frozenset(['delivery_id', 'match_id', 'innings_no', 'over_no', 'ball_in_over', 'delivery_seq', 'batting_team_id', 'bowling_team_id', 'batter_id', 'bowler_id', 'non_striker_id', 'runs_off_bat', 'runs_extras', 'runs_total', 'bowler_runs', 'wides', 'noballs', 'byes', 'legbyes', 'penalty', 'is_legal_delivery', 'is_ball_faced', 'is_dot_ball', 'is_boundary_4', 'is_boundary_6', 'is_wicket', 'is_bowler_wicket', 'is_batter_dismissal', 'wicket_kind', 'player_out_id', 'fielder_1', 'phase', 'phase_order', 'is_super_over']),
    'fact_squads': frozenset(['match_id', 'team_id', 'player_id']),
    'agg_batting_summary': frozenset(['player_id', 'player_name', 'matches', 'innings', 'not_outs', 'runs', 'balls_faced', 'dismissals', 'average', 'strike_rate', 'fours', 'sixes', 'fifties', 'hundreds', 'highest_score']),
    'agg_bowling_summary': frozenset(['player_id', 'player_name', 'matches', 'innings', 'balls', 'runs_conceded', 'wickets', 'economy', 'average', 'strike_rate', 'dot_balls', 'four_wicket_hauls', 'five_wicket_hauls', 'best_bowling_wickets', 'best_bowling_runs']),
}
