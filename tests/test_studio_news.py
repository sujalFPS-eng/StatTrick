"""Chart Studio and news tests. Synthetic data only: no database, no network, no model calls."""
import os

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ["STATTRICK_PRELOAD"] = "0"
os.environ.pop("GEMINI_API_KEY", None)

import pandas as pd
import pytest

from api import news, studio
from api.store import DataStore

NAMES = ["Bukayo Saka", "Lamine Yamal", "Phil Foden", "Rodri", "Rodrigo Hernández", "Kevin Rodrigues", "Kai Havertz"]


@pytest.fixture(scope="module")
def store():
    rows = []
    for i, n in enumerate(NAMES):
        rows.append({"player": n, "squad": f"C{i}", "league": "L", "pos_clean": "WINGER" if i < 3 else "CM",
                     "age_clean": 22.0 + i, "min": 3000.0, "actual_value_m": 50.0 + i, "pkey": f"k{i}",
                     "xg_per90": 0.1 * i, "xag_per90": 0.2, "prgc_per90": 1.0 + i, "sh_per90": 2.0, "gls_per90": 0.3,
                     "ast_per90": 0.2, "prgp_per90": 3.0, "tkl_per90": 1.0, "int_per90": 0.5, "sot_per90": 1.0})
    tl = pd.DataFrame([{"pkey": "k0", "player": "Bukayo Saka", "season": s, "squad": "C0", "min": m, "xg_per90": x}
                       for s, m, x in [("2024-2025", 2500, 0.3), ("2025-2026", 2700, 0.4)]])
    vh = pd.DataFrame({"pkey": ["k0"] * 3, "date": pd.to_datetime(["2026-01-01", "2025-01-01", "2025-07-01"]), "value_m": [50.0, 40.0, None]})
    return DataStore(players_raw=pd.DataFrame(rows), timeline=tl, value_history=vh)


def test_parse_finds_full_names_surnames_and_stats(store):
    r = studio.parse(store, "Compare Yamal and Bukayo Saka on xA, carries and shots on target")
    assert r["players"] == ["Lamine Yamal", "Bukayo Saka"]               # typed order, surname or full name
    assert r["stats"] == ["xag_per90", "prgc_per90", "sot_per90"]      # typed order, no double "shots"
    assert r["chart"] == "bar" and r["source"] == "rules"


def test_parse_accents_typos_and_ambiguity(store):
    assert studio.parse(store, "rodrigo hernandez radar")["players"] == ["Rodrigo Hernández"]
    r = studio.parse(store, "havrtz xg")                                            # close spelling: ask, don't guess
    assert r["players"] == [] and r["suggestions"] == [{"typed": "havrtz", "options": ["Kai Havertz"], "picked": None}]
    beste = DataStore(players_raw=store.players.assign(player=["Jan-Niklas Beste", *NAMES[1:]]))
    r = studio.parse(beste, "best striker ever")                                    # a common word isn't a typo of a name
    assert r["players"] == [] and r["suggestions"] == []
    r = studio.parse(store, "Foden vs Rodrigues scatter xg and carries")
    assert r["chart"] == "scatter" and r["stats"] == ["xg_per90", "prgc_per90"]


def test_parse_defaults_and_no_player(store):
    r = studio.parse(store, "Saka profile")
    assert r["chart"] == "radar" and len(r["stats"]) == 5                       # position template
    r = studio.parse(store, "who is the best striker")
    assert r["players"] == [] and r["notes"]


def test_data_bar_radar_scatter_line(store):
    bar = studio.data(store, ["Bukayo Saka", "Nobody"], ["xg_per90", "not_a_column"], "bar")
    assert bar["players"] == ["Bukayo Saka"] and bar["stats"] == ["xg_per90"]
    assert bar["rows"][0]["values"]["xg_per90"] == 0.0

    sc = studio.data(store, ["Bukayo Saka"], ["xg_per90", "prgc_per90"], "scatter")
    assert {p["player"] for p in sc["points"]} == {"Bukayo Saka", "Lamine Yamal", "Phil Foden"}   # same position pool

    raw = store.players.assign(min=[3000.0, 3000.0, 30.0] + [3000.0] * 4)          # half an hour of football isn't a rate
    few = DataStore(players_raw=raw)
    names = lambda who: {p["player"] for p in studio.data(few, [who], ["xg_per90", "prgc_per90"], "scatter")["points"]}      # noqa: E731
    assert "Phil Foden" not in names("Bukayo Saka") and "Phil Foden" not in names("Phil Foden")
    # a full career, but almost none of it with progressive carries recorded
    few = DataStore(players_raw=store.players.assign(min=3000.0, adv_minutes_share=[1.0, 1.0, 0.01] + [1.0] * 4))
    assert "Phil Foden" not in names("Bukayo Saka")
    assert "Phil Foden" in {p["player"] for p in studio.data(few, ["Bukayo Saka"], ["xg_per90", "xag_per90"], "scatter")["points"]}

    line = studio.data(store, ["Bukayo Saka"], ["xg_per90"], "line")
    assert [p["value"] for p in line["series"][0]["points"]] == [0.3, 0.4]


@pytest.mark.parametrize("text,chart,stats", [
    ("Pizza for Saka", "pizza", None), ("Saka strengths and weaknesses", "pizza", None), ("Saka wheel", "pizza", None),
    ("Where does Saka rank for xG", "swarm", ["xg_per90"]), ("Where does Saka rank for forward passes", "swarm", ["prgp_per90"]), ("Beeswarm of Saka tackles", "swarm", ["tkl_per90"]),
    ("Saka shots compared to other wingers", "swarm", ["sh_per90"]),
    ("Head to head Saka and Yamal", "butterfly", None), ("h2h Saka Yamal xG and xA", "butterfly", ["xg_per90", "xag_per90"]),
    ("Saka market value history", "value", ["actual_value_m"]), ("Saka price over the years", "value", ["actual_value_m"]),
    ("Saka vs Yamal on xG and xA", "bar", ["xg_per90", "xag_per90"]),              # two players: compare, not scatter
    ("Scatter xG against xA for Saka and Yamal", "scatter", ["xg_per90", "xag_per90"]),
    ("Saka xG vs xA", "scatter", ["xg_per90", "xag_per90"]),
    ("Saka vs Yamal", "butterfly", None), ("Radar for Saka vs Yamal", "radar", None),
    ("Saka xG over the seasons", "line", ["xg_per90"]), ("Saka xG percentile", "percentile", ["xg_per90"]),
])
def test_parse_chart_words(store, text, chart, stats):
    r = studio.parse(store, text)
    assert r["chart"] == chart and r["players"][0] == "Bukayo Saka"
    assert r["stats"] == stats if stats else len(r["stats"]) >= 5


def test_chart_words_match_whole_words_only():
    assert studio.find_chart("Barcola", 1, 0) == "radar"                         # not "bar"


def test_a_chart_that_does_not_suit_the_player_count_says_so(store):
    one = studio.parse(store, "Head to head for Saka")
    assert one["chart"] == "percentile" and "two players" in one["notes"][0]
    three = studio.data(store, NAMES[:3], ["xg_per90"], "butterfly")
    assert three["chart"] == "bar" and len(three["rows"]) == 3 and three["notes"]


def test_data_pizza_swarm_butterfly_value(store):
    pizza = studio.data(store, ["Lamine Yamal", "Phil Foden"], [], "pizza")
    assert pizza["players"] == ["Lamine Yamal"] and pizza["notes"]
    assert "saves_per90" not in pizza["stats"] and set(pizza["rows"][0]["percentiles"]) == set(pizza["stats"])

    swarm = studio.data(store, ["Bukayo Saka"], ["prgc_per90", "xg_per90"], "swarm")
    assert swarm["stats"] == ["prgc_per90"] and len(swarm["points"]) == 3 and swarm["points"][0]["x"] == 1.0

    fly = studio.data(store, ["Bukayo Saka", "Kai Havertz"], ["prgc_per90"], "butterfly")
    assert fly["basis_position"] == "WINGER" and [r["player"] for r in fly["rows"]] == ["Bukayo Saka", "Kai Havertz"]

    value = studio.data(store, ["Bukayo Saka", "Rodri"], [], "value")
    assert value["series"][0]["points"] == [{"date": "2025-01-01", "value": 40.0}, {"date": "2026-01-01", "value": 50.0}]
    assert value["series"][1]["points"] == []


def _famous():
    """name, club, position, value; plus what Transfermarkt calls them."""
    who = [("Martin Ødegaard", "Arsenal", "CAM", 65, "Martin Ødegaard"), ("Jens Odgaard", "Bologna", "ST", 8, "Jens Odgaard"),
           ("Gabriel Magalhães", "Arsenal", "CB", 75, "Gabriel"), ("Tiago Gabriel", "Lecce", "CB", 15, "Tiago Gabriel"), ("Gabriel Jesus", "Barcelona", "ST", 17, "Gabriel Jesus"),
           ("Jude Bellingham", "Real Madrid", "CAM", 140, "Jude Bellingham"), ("Jobe Bellingham", "Borussia Dortmund", "CM", 30, "Jobe Bellingham"),
           ("Bruno Fernandes", "Manchester United", "CAM", 40, "Bruno Fernandes"), ("Bruno Guimarães", "Newcastle United", "CM", 80, "Bruno Guimarães"), ("Enzo Fernández", "Chelsea", "CM", 80, "Enzo Fernández"),
           ("Ben White", "Arsenal", "FULLBACK", 30, "Ben White"), ("Morgan Gibbs-White", "Nottingham Forest", "CAM", 60, "Morgan Gibbs-White"),
           ("Vinicius Júnior", "Real Madrid", "WINGER", 140, "Vinicius Junior"), ("Kevin De Bruyne", "Napoli", "CM", 8, "Kevin De Bruyne"),
           ("Alexander Isak", "Liverpool", "ST", 100, "Alexander Isak"), ("Florian Wirtz", "Liverpool", "CAM", 120, "Florian Wirtz"),
           ("Bukayo Saka", "Arsenal", "WINGER", 110, "Bukayo Saka"), ("Cole Palmer", "Chelsea", "CAM", 100, "Cole Palmer"), ("David Raya", "Arsenal", "GK", 40, "David Raya")]
    rows = [{"player": n, "squad": c, "league": "La Liga" if c in ("Barcelona", "Real Madrid") else "Premier League", "pos_clean": pos, "age_clean": 20.0 + i, "min": 3000.0,
             "actual_value_m": float(v), "pkey": f"p{i}", "tm_match_name": tm, "dob": f"2000-01-{i + 1:02d}", **{f"{s}_per90": 0.1 * (i + 1) for s in
             ("gls", "ast", "xg", "xag", "sh", "sot", "prgp", "prgc", "tkl", "int", "clr", "blk", "aer_won", "saves", "psxg_net")}} for i, (n, c, pos, v, tm) in enumerate(who)]
    race = pd.DataFrame([{"player_name": n, "team_title": c, "league": lg, "season": "2026-2027", "games": 9, "time": 800, "goals": g, "assists": a, "g_plus_a": g + a, "xG": 4.0, "xA": 2.0}
                         for n, c, lg, g, a in [("Alexander Isak", "Liverpool", "Premier League", 7, 1), ("Vinicius Junior", "Real Madrid", "La Liga", 9, 5),
                                                ("Unknown Kid", "Chelsea", "Premier League", 8, 0), ("Gabriel", "Arsenal", "Premier League", 2, 0)]])
    return DataStore(players_raw=pd.DataFrame(rows), race=race)


@pytest.fixture(scope="module")
def famous():
    return _famous()


@pytest.mark.parametrize("text,players", [
    ("Odegaard passes", ["Martin Ødegaard"]), ("Gabriel tackles", ["Gabriel Magalhães"]), ("Vini Jr goals", ["Vinicius Júnior"]), ("KDB", ["Kevin De Bruyne"]),
    ("pizza for de bruyne", ["Kevin De Bruyne"]), ("White tackles", ["Ben White"]), ("Bruno Fernandes xG", ["Bruno Fernandes"]), ("Arsenal Saka goals", ["Bukayo Saka"]),
])
def test_the_player_people_mean(famous, text, players):
    assert studio.parse(famous, text)["players"] == players


def test_a_famous_surname_is_taken_and_said(famous):
    r = studio.parse(famous, "Bellingham radar")
    assert r["players"] == ["Jude Bellingham"] and r["notes"] == ["Took 'Bellingham' to mean Jude Bellingham."]
    assert r["suggestions"] == [{"typed": "bellingham", "options": ["Jude Bellingham", "Jobe Bellingham"], "picked": "Jude Bellingham"}]


@pytest.mark.parametrize("text,options", [
    ("Bruno goals", ["Bruno Guimarães", "Bruno Fernandes"]),                       # a first name two stars share
    ("Bruno Fernandez goals", ["Bruno Fernandes"]),                                # not Enzo Fernández
    ("Kevin de bruyn", ["Kevin De Bruyne"]), ("Ruben Palmer goals", ["Cole Palmer"]),
])
def test_unsure_names_are_offered_not_drawn(famous, text, options):
    r = studio.parse(famous, text)
    assert r["players"] == [] and [s["options"] for s in r["suggestions"]] == [options] and r["suggestions"][0]["picked"] is None


def test_what_was_dropped_is_said(famous):
    said = lambda t: " ".join(studio.parse(famous, t)["notes"])      # noqa: E731
    assert "Messi isn't in our data" in said("Messi vs Ronaldo") and "Ronaldo isn't" in said("Messi vs Ronaldo")
    assert "yellow cards" in said("Saka yellow cards")
    assert "Alexander Isak was left out" in said("Saka, Palmer, Wirtz, KDB and Isak goals")
    assert "'wibble'" in said("wibble") and "expected goals was left out" in said("Isak goals and xG per season")
    assert "not clubs" in said("compare Arsenal and Chelsea")


@pytest.mark.parametrize("text,chart", [("how much is Wirtz worth", "value"), ("Palmer's price over the last 3 years", "value"), ("Saka vs Palmer price", "value"),
                                        ("Isak goals and xG per season", "line"), ("scatter age against market value for Saka", "scatter")])
def test_price_and_season_words(famous, text, chart):
    assert studio.parse(famous, text)["chart"] == chart


@pytest.mark.parametrize("text,want", [
    ("top 10 scorers this season", {"stat": "goals", "basis": "season", "limit": 10}), ("top 5 assists in Serie A", {"stat": "assists", "basis": "season", "limit": 5, "league": "Serie A"}),
    ("Who has the best xG in La Liga", {"stat": "xg_per90", "basis": "per90", "league": "La Liga"}), ("best strikers by xG under 23", {"stat": "xg_per90", "position": ["ST"], "under_age": 23.0}),
    ("best striker in the premier league", {"stat": "gls_per90", "basis": "per90", "position": ["ST"], "league": "Premier League"}), ("top scorers at Arsenal", {"stat": "goals", "club": "Arsenal"}),
    ("best goalkeepers", {"stat": "psxg_net_per90", "position": ["GK"]}), ("most valuable players under 20", {"stat": "actual_value_m", "under_age": 20.0}),
])
def test_parse_leaderboards(famous, text, want):
    r = studio.parse(famous, text)
    assert r["chart"] == "top" and r["players"] == [] and r["stats"] == [r["top"]["stat"]]
    assert {k: r["top"][k] for k in want} == want


def test_leaderboard_data(famous):
    r = studio.top(famous, "goals", "season")
    assert r["title"] == "Vinicius Júnior leads the top five leagues for goals this season: 9" and "up to 9 played" in r["source"]
    assert [(x["player"], x["value"], x["linked"]) for x in r["rows"]] == [("Vinicius Júnior", 9, True), ("Unknown Kid", 8, False), ("Alexander Isak", 7, True), ("Gabriel Magalhães", 2, True)]
    assert [x["player"] for x in studio.top(famous, "goals", "season", league="Premier League")["rows"]][0] == "Unknown Kid"
    assert [x["player"] for x in studio.top(famous, "goals", "season", position=["ST"])["rows"]] == ["Alexander Isak"]
    xg = studio.top(famous, "xg_per90", club="arsenal")
    assert {x["squad"] for x in xg["rows"]} == {"Arsenal"} and "David Raya" not in {x["player"] for x in xg["rows"]}
    assert [x["player"] for x in studio.top(famous, "psxg_net_per90")["rows"]] == []      # 1.9 a game is a data error
    assert studio.top(famous, "nonsense")["stats"] == ["gls_per90"] and studio.top(famous, "xg_per90", league="Ligue 1")["rows"] == []


@pytest.mark.parametrize("text,position", [
    ("top 5 centre-backs for clearances", ["CB"]), ("top 5 centre backs under 25 for clearances", ["CB"]), ("best center-backs for blocks", ["CB"]), ("best full-backs for tackles", ["FULLBACK"]),
    ("best left wing-backs", ["FULLBACK"]), ("top wingers for xA", ["WINGER"]), ("best centre-forwards", ["ST"]), ("best number 10s", ["CAM"]), ("top defensive midfielders for tackles", ["CDM"]),
    ("best goalkeepers", ["GK"]), ("best wingers and strikers", ["ST", "WINGER"]), ("top 5 passers in midfield", ["CM", "CDM", "CAM"])])
def test_position_words_are_never_names(famous, text, position):
    r = studio.parse(famous, text)
    assert r["chart"] == "top" and r["top"]["position"] == position and r["suggestions"] == [] and r["players"] == []


def _with_race(famous, rows):
    race = pd.DataFrame([{"league": "Premier League", "games": 9, "time": 700, "season": "2026-2027", **r} for r in rows])
    return DataStore(players_raw=famous.players.drop(columns="priced_at"), race=race)


def test_filtered_leaderboard_owns_up_to_who_it_cannot_place(famous):
    store = _with_race(famous, [{"player_name": "Alexander Isak", "team_title": "X", "position": "F S", "goals": 4}, {"player_name": "Kid A", "team_title": "X", "position": "F S", "goals": 5},
                                {"player_name": "Back B", "team_title": "X", "position": "D", "goals": 6}])
    r = studio.top(store, "goals", "season", position=["ST"])
    assert [x["player"] for x in r["rows"]] == ["Alexander Isak"] and r["left_out"] == 1      # a defender can't be the missing striker
    assert r["title"].startswith("Among players StatTrick prices, Alexander Isak leads") and "Kid A (5)" in r["notes"][0]
    back = studio.top(store, "goals", "season", position=["CB", "FULLBACK"])                    # the letter is enough for "defenders"
    assert back["rows"][0]["player"] == "Back B" and back["left_out"] == 0 and back["title"].startswith("Back B leads")
    assert studio.top(store, "goals", "season", under_age=50)["left_out"] == 2
    assert studio.top(store, "goals", "season")["left_out"] == 0


def test_leaderboard_ties_and_two_club_players(famous):
    r = studio.top(_with_race(famous, [{"player_name": "Alexander Isak", "team_title": "Elsewhere,Nowhere", "position": "F", "goals": 7}]
                              + [{"player_name": f"Kid {i}", "team_title": "One,Two", "position": "M", "goals": 3} for i in range(4)]), "goals", "season", limit=3)
    assert r["rows"][0]["squad"] == famous.row("Alexander Isak")["squad"] and r["rows"][1]["squad"] == "One / Two"
    assert r["notes"] == ["2 more players are level with the last one shown, on 3."]


def test_keepers_get_keeper_stats(famous):
    r = studio.data(famous, ["David Raya"], ["gls_per90"], "percentile")
    assert "gls_per90" not in r["stats"] and "saves_per90" in r["stats"] and r["notes"]
    r = studio.data(famous, ["Bukayo Saka", "David Raya"], ["xg_per90"], "butterfly")
    assert r["comparable"] is False and r["chart"] == "bar" and r["rows"][1]["percentiles"] == {"xg_per90": None}


FEED = """<?xml version="1.0"?><rss><channel>
<item><title>Arsenal agree deal for Lamine Yamal - The Sun</title><link>https://news.example/1</link>
<source url="https://thesun.co.uk">The Sun</source><pubDate>Sun, 20 Dec 2026 10:00:00 GMT</pubDate>
<description>&lt;b&gt;Big&lt;/b&gt; fee</description></item>
<item><title>Match report: Saka scores twice</title><link>https://news.example/2</link><pubDate>Sat, 19 Dec 2026 18:00:00 GMT</pubDate></item>
<item><title>No link</title></item>
</channel></rss>"""


def test_parse_feed_and_tagging():
    items = news.parse_feed(FEED, outlet="BBC Sport")
    assert len(items) == 2
    assert items[0]["title"] == "Arsenal agree deal for Lamine Yamal" and items[0]["source"] == "The Sun"
    assert items[0]["summary"] == "Big fee" and items[1]["source"] == "BBC Sport"
    assert [news.is_transfer(i) for i in items] == [True, False]
    tagged = news.tag_players(items, NAMES)
    assert tagged[0]["players"] == ["Lamine Yamal"] and tagged[1]["players"] == []     # surname alone isn't enough
    assert news.parse_feed("not xml") == []


def test_cache_survives_a_dead_feed_and_dedupes():
    calls = []

    def fetch(url):
        calls.append(url)
        if "bbci" in url:
            raise OSError("down")
        return FEED
    c = news.NewsCache(fetch=fetch)
    items = c.general()
    titles = [i["title"] for i in items]
    assert len(titles) == len(set(titles)) == 2
    n = len(calls)
    c.general()
    assert len(calls) == n                   # second call served from cache


def test_roundup_drops_uncited_sentences(monkeypatch):
    items = news.parse_feed(FEED)
    monkeypatch.setattr(news.llm, "available", lambda: True)
    monkeypatch.setattr(news.llm, "generate_json", lambda p: {"sentences": [
        {"text": "Arsenal agreed a deal for Yamal, The Sun reports.", "cites": [1]},
        {"text": "Invented claim.", "cites": [9]},
        {"text": "No citation at all.", "cites": []}]})
    r = news.build_roundup(items)
    assert [s["text"] for s in r["sentences"]] == ["Arsenal agreed a deal for Yamal, The Sun reports."]
    assert r["sources"][0]["link"] == "https://news.example/1"


def test_roundup_without_key():
    assert news.build_roundup(news.parse_feed(FEED)) == {"available": False, "sentences": [], "sources": []}


def _item(title, link="https://news.google.com/rss/articles/x", source="Reuters", summary=""):
    return {"title": title, "link": link, "source": source, "summary": summary}


@pytest.mark.parametrize("title,source", [
    ("NFL trade rumours: receiver on the move", "Reuters"),
    ("Dallas Cowboys sign free agent", "Reuters"),
    ("Quarterback agrees contract extension", "Reuters"),
    ("College football transfer portal tracker", "ESPN"),
    ("Ohio State football lands transfer", "Local Paper"),
    ("Receiver signs new deal", "NFL.com"),
    ("Fast bowler signs Indian Premier League cricket deal", "Reuters"),
])
def test_other_sports_are_dropped_from_searches(title, source):
    assert not news.is_soccer(_item(title, source=source))


@pytest.mark.parametrize("title", [
    "Eagles agree fee for Lens defender",                       # Crystal Palace, not Philadelphia
    "Saints sign striker on loan",
    "Bayern Munich open contract talks",
    "Boxing Day fixtures: the deals that could follow",
    "Premier League stadium to host NFL game",
])
def test_soccer_stories_are_kept(title):
    assert news.is_soccer(_item(title))


def test_other_sport_links_are_dropped_from_outlet_feeds():
    assert not news.is_soccer(_item("Star signs", "https://www.espn.com/nfl/story/_/id/1/star"), searched=False)
    assert not news.is_soccer(_item("Star wins", "https://www.skysports.com/darts/news/12040/1/star"), searched=False)
    assert news.is_soccer(_item("Rugby Town sign Smith", "https://www.skysports.com/football/news/11095/1/x"), searched=False)


def test_feed_and_player_searches_are_soccer_only():
    urls = []

    def fetch(url):
        urls.append(url)
        return FEED.replace("Match report: Saka scores twice", "NFL: quarterback signs")
    c = news.NewsCache(fetch=fetch)
    c.player("Bukayo Saka", "Arsenal")
    assert "%22Arsenal%22%20OR%20%22soccer%22" in urls[0] and "-NFL" in urls[0]
    assert [i["title"] for i in c.player("Bukayo Saka", "Arsenal")] == ["Arsenal agree deal for Lamine Yamal"]
    c.general()
    assert "https://www.skysports.com/rss/11095" in urls and not any("12040" in u for u in urls)


@pytest.mark.parametrize("text", ["Dallas Cowboys top scorers", "Patrick Mahomes passing yards vs Josh Allen", "best NFL quarterbacks"])
def test_other_sports_draw_nothing(famous, text):
    got = studio.parse(famous, text)
    assert (got["players"], got["suggestions"], got["top"]) == ([], [], None)
    assert "only covers soccer" in got["notes"][0]


def test_fotmob_ages_and_positions_place_players_without_a_page(famous):
    from api.store import add_fotmob_bio
    race = pd.DataFrame([{"player_name": "Kid A", "team_title": "X", "goals": 8}, {"player_name": "Old B", "team_title": "X", "goals": 9}]).assign(
        league="Premier League", games=9, time=700, season="2026-2027", position="F")
    ids = pd.DataFrame({"player_name": ["Kid A", "Old B"], "team_title": "X", "fotmob_id": [1, 2]})
    bios = pd.DataFrame({"fotmob_id": [1, 2], "date_of_birth": ["2006-05-05", "1990-01-01"], "sub_position": ["Right Winger", "Centre-Forward"]})
    race = add_fotmob_bio(race, ids, bios, today=pd.Timestamp("2026-12-24"))
    store = DataStore(players_raw=famous.players.drop(columns="priced_at"), race=race)
    young = studio.top(store, "goals", basis="season", under_age=21)
    assert [r["player"] for r in young["rows"]] == ["Kid A"] and young["left_out"] == 0
    assert [r["player"] for r in studio.top(store, "goals", basis="season", position=["ST"])["rows"]] == ["Old B"]
