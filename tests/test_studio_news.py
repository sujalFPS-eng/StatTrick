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
    return DataStore(players_raw=pd.DataFrame(rows), timeline=tl)


def test_parse_finds_full_names_surnames_and_stats(store):
    r = studio.parse(store, "Compare Yamal and Bukayo Saka on xA, carries and shots on target")
    assert r["players"] == ["Lamine Yamal", "Bukayo Saka"]               # typed order, surname or full name
    assert r["stats"] == ["xag_per90", "prgc_per90", "sot_per90"]      # typed order, no double "shots"
    assert r["chart"] == "bar" and r["source"] == "rules"


def test_parse_accents_typos_and_ambiguity(store):
    assert studio.parse(store, "rodrigo hernandez radar")["players"] == ["Rodrigo Hernández"]
    assert studio.parse(store, "havrtz xg")["players"] == ["Kai Havertz"]           # close spelling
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

    line = studio.data(store, ["Bukayo Saka"], ["xg_per90"], "line")
    assert [p["value"] for p in line["series"][0]["points"]] == [0.3, 0.4]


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
