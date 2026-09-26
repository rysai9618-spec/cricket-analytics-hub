"""Reference mappings used to normalise teams, venues and cities.

Every mapping in this file was derived from the actual dataset - the raw value
counts were inspected before anything was written here - and the venue mapping
is cross-checked: the canonical venues account for exactly the 1,243 matches.

Rules applied
-------------
Teams
    Only genuine franchise *renames* are merged. Defunct franchises are kept
    separate, because they are different clubs, not renames of a current one.
Venues
    Cricsheet writes the same ground in several forms - with a city suffix,
    with an extra area suffix, and under its historical name. All forms of one
    physical ground are collapsed to a single canonical venue.
Cities
    Canonical city = the most frequently recorded city for that venue, with
    city renames normalised (Bangalore -> Bengaluru). Where Cricsheet records
    no city, the venue's canonical city fills the gap.

The raw values are never discarded - the cleaned tables keep `*_raw` columns.
"""

from __future__ import annotations

# --------------------------------------------------------------------------
# Teams
# --------------------------------------------------------------------------

# Raw name -> canonical franchise name.
TEAM_CANONICAL: dict[str, str] = {
    # Renames (same franchise, new name)
    "Delhi Daredevils": "Delhi Capitals",
    "Kings XI Punjab": "Punjab Kings",
    "Royal Challengers Bangalore": "Royal Challengers Bengaluru",
    "Rising Pune Supergiant": "Rising Pune Supergiants",  # singular/plural variant
}

# Kept separate on purpose - these are different clubs, not renames:
#   Deccan Chargers (2008-2012, folded), Kochi Tuskers Kerala (2011, folded),
#   Gujarat Lions (2016-2017, folded), Sunrisers Hyderabad (2013+, new franchise).
TEAM_DEFUNCT = frozenset(
    {"Deccan Chargers", "Kochi Tuskers Kerala", "Gujarat Lions"}
)

# --------------------------------------------------------------------------
# Venues    raw venue name -> (canonical venue, canonical city)
# --------------------------------------------------------------------------

VENUE_CANONICAL: dict[str, tuple[str, str]] = {
    # Delhi: Feroz Shah Kotla is the ground's historical name.
    "Arun Jaitley Stadium": ("Arun Jaitley Stadium", "Delhi"),
    "Arun Jaitley Stadium, Delhi": ("Arun Jaitley Stadium", "Delhi"),
    "Feroz Shah Kotla": ("Arun Jaitley Stadium", "Delhi"),

    "Barabati Stadium": ("Barabati Stadium", "Cuttack"),
    "Barsapara Cricket Stadium, Guwahati": ("Barsapara Cricket Stadium", "Guwahati"),
    "Bharat Ratna Shri Atal Bihari Vajpayee Ekana Cricket Stadium, Lucknow": (
        "Bharat Ratna Shri Atal Bihari Vajpayee Ekana Cricket Stadium", "Lucknow"),

    "Brabourne Stadium": ("Brabourne Stadium", "Mumbai"),
    "Brabourne Stadium, Mumbai": ("Brabourne Stadium", "Mumbai"),

    "Buffalo Park": ("Buffalo Park", "East London"),
    "De Beers Diamond Oval": ("De Beers Diamond Oval", "Kimberley"),

    # DY Patil is physically in Navi Mumbai; Cricsheet records Mumbai more often.
    "Dr DY Patil Sports Academy": ("Dr DY Patil Sports Academy", "Mumbai"),
    "Dr DY Patil Sports Academy, Mumbai": ("Dr DY Patil Sports Academy", "Mumbai"),

    "Dr. Y.S. Rajasekhara Reddy ACA-VDCA Cricket Stadium": (
        "Dr. Y.S. Rajasekhara Reddy ACA-VDCA Cricket Stadium", "Visakhapatnam"),
    "Dr. Y.S. Rajasekhara Reddy ACA-VDCA Cricket Stadium, Visakhapatnam": (
        "Dr. Y.S. Rajasekhara Reddy ACA-VDCA Cricket Stadium", "Visakhapatnam"),

    "Dubai International Cricket Stadium": ("Dubai International Cricket Stadium", "Dubai"),

    "Eden Gardens": ("Eden Gardens", "Kolkata"),
    "Eden Gardens, Kolkata": ("Eden Gardens", "Kolkata"),

    "Green Park": ("Green Park", "Kanpur"),

    "Himachal Pradesh Cricket Association Stadium": (
        "Himachal Pradesh Cricket Association Stadium", "Dharamsala"),
    "Himachal Pradesh Cricket Association Stadium, Dharamsala": (
        "Himachal Pradesh Cricket Association Stadium", "Dharamsala"),

    "Holkar Cricket Stadium": ("Holkar Cricket Stadium", "Indore"),
    "JSCA International Stadium Complex": ("JSCA International Stadium Complex", "Ranchi"),
    "Kingsmead": ("Kingsmead", "Durban"),

    # Chinnaswamy appears with three spellings; city standardised to Bengaluru.
    "M Chinnaswamy Stadium": ("M Chinnaswamy Stadium", "Bengaluru"),
    "M Chinnaswamy Stadium, Bengaluru": ("M Chinnaswamy Stadium", "Bengaluru"),
    "M.Chinnaswamy Stadium": ("M Chinnaswamy Stadium", "Bengaluru"),

    "MA Chidambaram Stadium": ("MA Chidambaram Stadium", "Chennai"),
    "MA Chidambaram Stadium, Chepauk": ("MA Chidambaram Stadium", "Chennai"),
    "MA Chidambaram Stadium, Chepauk, Chennai": ("MA Chidambaram Stadium", "Chennai"),

    "Maharaja Yadavindra Singh International Cricket Stadium, Mullanpur": (
        "Maharaja Yadavindra Singh International Cricket Stadium", "Mohali"),
    "Maharaja Yadavindra Singh International Cricket Stadium, New Chandigarh": (
        "Maharaja Yadavindra Singh International Cricket Stadium", "Mohali"),

    # Subrata Roy Sahara Stadium was this ground's original name.
    "Maharashtra Cricket Association Stadium": ("Maharashtra Cricket Association Stadium", "Pune"),
    "Maharashtra Cricket Association Stadium, Pune": ("Maharashtra Cricket Association Stadium", "Pune"),
    "Subrata Roy Sahara Stadium": ("Maharashtra Cricket Association Stadium", "Pune"),

    # Sardar Patel Stadium, Motera was renamed Narendra Modi Stadium.
    "Narendra Modi Stadium, Ahmedabad": ("Narendra Modi Stadium", "Ahmedabad"),
    "Sardar Patel Stadium, Motera": ("Narendra Modi Stadium", "Ahmedabad"),

    "Nehru Stadium": ("Nehru Stadium", "Kochi"),
    "New Wanderers Stadium": ("New Wanderers Stadium", "Johannesburg"),
    "Newlands": ("Newlands", "Cape Town"),
    "OUTsurance Oval": ("OUTsurance Oval", "Bloemfontein"),

    # Cricsheet labels this Mohali ground's city as "Chandigarh"; following the
    # majority-recorded-city rule keeps it as Chandigarh.
    "Punjab Cricket Association IS Bindra Stadium": (
        "Punjab Cricket Association IS Bindra Stadium", "Chandigarh"),
    "Punjab Cricket Association IS Bindra Stadium, Mohali": (
        "Punjab Cricket Association IS Bindra Stadium", "Chandigarh"),
    "Punjab Cricket Association IS Bindra Stadium, Mohali, Chandigarh": (
        "Punjab Cricket Association IS Bindra Stadium", "Chandigarh"),
    "Punjab Cricket Association Stadium, Mohali": (
        "Punjab Cricket Association IS Bindra Stadium", "Chandigarh"),

    "Rajiv Gandhi International Stadium": ("Rajiv Gandhi International Stadium", "Hyderabad"),
    "Rajiv Gandhi International Stadium, Uppal": ("Rajiv Gandhi International Stadium", "Hyderabad"),
    "Rajiv Gandhi International Stadium, Uppal, Hyderabad": ("Rajiv Gandhi International Stadium", "Hyderabad"),

    "Saurashtra Cricket Association Stadium": ("Saurashtra Cricket Association Stadium", "Rajkot"),
    "Sawai Mansingh Stadium": ("Sawai Mansingh Stadium", "Jaipur"),
    "Sawai Mansingh Stadium, Jaipur": ("Sawai Mansingh Stadium", "Jaipur"),
    "Shaheed Veer Narayan Singh International Stadium": (
        "Shaheed Veer Narayan Singh International Stadium", "Raipur"),
    "Shaheed Veer Narayan Singh International Stadium, Raipur": (
        "Shaheed Veer Narayan Singh International Stadium", "Raipur"),

    "Sharjah Cricket Stadium": ("Sharjah Cricket Stadium", "Sharjah"),

    # Zayed Cricket Stadium is the same Abu Dhabi ground under its other name.
    "Sheikh Zayed Stadium": ("Sheikh Zayed Stadium", "Abu Dhabi"),
    "Zayed Cricket Stadium, Abu Dhabi": ("Sheikh Zayed Stadium", "Abu Dhabi"),

    "St George's Park": ("St George's Park", "Port Elizabeth"),
    "SuperSport Park": ("SuperSport Park", "Centurion"),
    "Vidarbha Cricket Association Stadium, Jamtha": (
        "Vidarbha Cricket Association Stadium", "Nagpur"),

    "Wankhede Stadium": ("Wankhede Stadium", "Mumbai"),
    "Wankhede Stadium, Mumbai": ("Wankhede Stadium", "Mumbai"),
}

# --------------------------------------------------------------------------
# Cities
# --------------------------------------------------------------------------

# City renames only. "Bengaluru" is the official current name of "Bangalore".
CITY_CANONICAL: dict[str, str] = {
    "Bangalore": "Bengaluru",
}


# --------------------------------------------------------------------------
# Lookup helpers
# --------------------------------------------------------------------------

def canonical_team(name: str | None) -> str | None:
    """Return the canonical franchise name for a raw team name."""
    if name is None:
        return None
    return TEAM_CANONICAL.get(name, name)


def canonical_city(name: str | None) -> str | None:
    """Normalise a city name; unknown cities pass through unchanged."""
    if name is None:
        return None
    return CITY_CANONICAL.get(name, name)


def canonical_venue(name: str | None) -> tuple[str | None, str | None, bool]:
    """Return ``(canonical_venue, canonical_city, was_mapped)`` for a raw venue."""
    if name is None:
        return None, None, False
    mapped = VENUE_CANONICAL.get(name)
    if mapped is None:
        return name, None, False
    venue, city = mapped
    return venue, canonical_city(city), True
