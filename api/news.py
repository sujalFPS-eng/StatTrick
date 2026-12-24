"""Transfer and player news with citations.

Items come from public RSS feeds of established outlets plus Google News searches, so every item
carries its outlet and a link to the original article. Feeds are fetched at most every
REFRESH_S seconds and kept in memory. Each item is tagged with the StatTrick players it
mentions (full-name match), so a player page can show its own news.

Soccer only: every outlet feed is that outlet's soccer feed, the Google searches exclude
American football, and `is_soccer` drops whatever still gets through.

The optional daily roundup asks Gemini to summarise the transfer items it is given, citing
each sentence as [n]. Citations are checked: a sentence citing an item that doesn't exist is
dropped, so every claim links back to a real article.
"""
from __future__ import annotations

import html
import re
import threading
import time
import urllib.parse
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

import requests

from api import llm
from src.common import name_key

FEEDS = {
    "BBC Sport": "https://feeds.bbci.co.uk/sport/football/rss.xml",
    "The Guardian": "https://www.theguardian.com/football/rss",
    # 11095 is Sky's football feed. 12040 is every sport (NFL, darts, cricket, ...).
    "Sky Sports": "https://www.skysports.com/rss/11095",
    "ESPN": "https://www.espn.com/espn/rss/soccer/news",
}
GOOGLE_NEWS = "https://news.google.com/rss/search?q={q}&hl=en-GB&gl=GB&ceid=GB:en"
SOCCER_TERMS = ["soccer", "Premier League", "La Liga", "Serie A", "Bundesliga", "Ligue 1"]
NOT_SOCCER = '-NFL -NCAA -quarterback -"college football" -"transfer portal"'
# "football" also means the NFL and US college football, so those are excluded. Naming leagues here
# instead would lean towards the Premier League; without when:7d, old window explainers come back.
TRANSFER_QUERY = f"football transfer {NOT_SOCCER} when:7d"


def _player_query(name: str, club: str | None = None) -> str:
    """A Google News query for a player, alongside their club or a soccer term so namesakes don't match."""
    terms = ([club.replace('"', "")] if club else []) + SOCCER_TERMS
    context = " OR ".join(f'"{t}"' for t in terms)
    return f'"{name}" ({context}) {NOT_SOCCER}'
REFRESH_S = 30 * 60
ROUNDUP_S = 6 * 3600
TIMEOUT_S = 10
UA = {"User-Agent": "StatTrick news reader (+https://github.com/sujalFPS-eng/StatTrick)"}
TRANSFER_WORDS = re.compile(r"\b(transfer|sign|signs|signed|signing|bid|loan|deal|fee|move|moves|talks|target|"
                            r"agree|agreed|swap|release clause|contract|extension|medical|here we go|window)\b", re.I)
# Sections in article links, e.g. espn.com/nfl/story/... or skysports.com/darts/news/...
OTHER_SPORT_PATH = re.compile(
    r"/(nfl|american-football|college-football|ncf|ncaa|us-sports?|nba|wnba|basketball|mlb|baseball|nhl|ice-hockey|"
    r"cricket|rugby|rugby-union|rugby-league|tennis|golf|boxing|mma|ufc|wwe|darts|snooker|f1|formula-?1|motorsport|"
    r"racing|horse-racing|cycling|athletics|netball|olympics)(/|$)", re.I)
OTHER_SPORT = re.compile(
    r"\b(nfl|super bowl|quarterbacks?|touchdowns?|linebackers?|wide receivers?|running backs?|tight ends?|cornerbacks?|"
    r"american football|(?:passing|rushing|receiving) yards|college football|state football|transfer portal|ncaa|redshirt|pro football|247sports|on3|"
    # NFL clubs by full name: the nicknames alone are also Palace (Eagles), Southampton (Saints), Kaizer Chiefs...
    r"arizona cardinals|atlanta falcons|baltimore ravens|buffalo bills|carolina panthers|chicago bears|"
    r"cincinnati bengals|cleveland browns|dallas cowboys|denver broncos|detroit lions|green bay packers|"
    r"houston texans|indianapolis colts|jacksonville jaguars|kansas city chiefs|las vegas raiders|"
    r"los angeles (?:chargers|rams)|miami dolphins|minnesota vikings|new england patriots|new orleans saints|"
    r"new york (?:giants|jets)|philadelphia eagles|pittsburgh steelers|san francisco 49ers|seattle seahawks|"
    r"tampa bay buccaneers|tennessee titans|washington commanders|"
    r"nba|wnba|basketball|mlb|baseball|nhl|ice hockey|cricket(?:er)?|rugby|tennis|golf(?:er)?|boxing(?! day)|boxer|"
    r"ufc|mma|wwe|darts|snooker|formula (?:1|one)|f1|nascar)\b", re.I)
SOCCER = re.compile(
    r"\b(soccer|footballers?|(?<!indian )premier league(?! darts)|la ?liga|serie a|bundesliga|ligue 1|"
    r"champions league|europa league|conference league|uefa|fifa|fa cup|carabao cup|efl|wsl|mls|"
    r"midfield(?:er)?s?|goalkeepers?|centre-backs?)\b", re.I)
TAG_RE = re.compile(r"<[^>]+>")


def _clean(text: str | None) -> str:
    return re.sub(r"\s+", " ", html.unescape(TAG_RE.sub(" ", text or ""))).strip()


def parse_feed(xml_text: str, outlet: str | None = None) -> list[dict]:
    """RSS 2.0 items -> dicts. Google News items name their real outlet in <source>."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []
    items = []
    for it in root.iter("item"):
        title = _clean(it.findtext("title"))
        link = (it.findtext("link") or "").strip()
        if not title or not link.startswith("http"):
            continue
        src = it.find("source")
        source = _clean(src.text) if src is not None and src.text else outlet or "Unknown"
        if src is not None and title.endswith(f" - {source}"):
            title = title[: -len(f" - {source}")]
        try:
            published = parsedate_to_datetime(it.findtext("pubDate") or "").isoformat()
        except (TypeError, ValueError):
            published = None
        items.append({"title": title, "link": link, "source": source, "published": published,
                      "summary": _clean(it.findtext("description"))[:300]})
    return items


def is_soccer(item: dict, searched: bool = True) -> bool:
    """False for a story about another sport.

    A link filed under another sport always fails. Wording is only checked for Google News
    results (`searched`), because outlets' soccer feeds are already sorted by an editor; there, a soccer
    word outweighs another sport's, so "Premier League stadium to host NFL game" stays.
    """
    if OTHER_SPORT_PATH.search(urllib.parse.urlsplit(item["link"]).path):
        return False
    if not searched:
        return True
    text = f"{item['title']} {item.get('summary', '')}"
    return not OTHER_SPORT.search(f"{text} {item['source']}") or bool(SOCCER.search(text))


def is_transfer(item: dict) -> bool:
    return bool(TRANSFER_WORDS.search(f"{item['title']} {item.get('summary', '')}"))


def tag_players(items: list[dict], names: list[str]) -> list[dict]:
    """Add `players`: StatTrick players whose full name appears in the title or summary."""
    keys = [(n, f" {name_key(n)} ") for n in names if len(name_key(n).split()) >= 2]
    for it in items:
        text = f" {name_key(it['title'] + ' ' + it.get('summary', ''))} "
        it["players"] = [n for n, k in keys if k in text]
    return items


def dedupe(items: list[dict]) -> list[dict]:
    seen, out = set(), []
    for it in sorted(items, key=lambda i: i.get("published") or "", reverse=True):
        k = name_key(it["title"])[:80]
        if k not in seen:
            seen.add(k)
            out.append(it)
    return out


class NewsCache:
    def __init__(self, fetch=None):
        self._fetch = fetch or self._http
        self._lock = threading.Lock()
        self._feeds: dict[str, tuple[float, list[dict]]] = {}
        self._roundup: tuple[float, dict] | None = None

    @staticmethod
    def _http(url: str) -> str:
        r = requests.get(url, headers=UA, timeout=TIMEOUT_S)
        r.raise_for_status()
        return r.text

    def _get(self, key: str, url: str, outlet: str | None) -> list[dict]:
        with self._lock:
            hit = self._feeds.get(key)
            if hit and time.time() - hit[0] < REFRESH_S:
                return hit[1]
        try:
            items = parse_feed(self._fetch(url), outlet)
            items = [it for it in items if is_soccer(it, searched=outlet is None)]
        except Exception:                      # one dead feed must not break the page
            items = hit[1] if hit else []
        with self._lock:
            self._feeds[key] = (time.time(), items)
        return items

    def general(self) -> list[dict]:
        items = []
        for outlet, url in FEEDS.items():
            items += [dict(i) for i in self._get(outlet, url, outlet)]
        q = urllib.parse.quote(TRANSFER_QUERY)
        items += [dict(i) for i in self._get("google:transfers", GOOGLE_NEWS.format(q=q), None)]
        return dedupe(items)

    def player(self, name: str, club: str | None = None) -> list[dict]:
        q = urllib.parse.quote(_player_query(name, club))
        return dedupe([dict(i) for i in self._get(f"google:{name_key(name)}", GOOGLE_NEWS.format(q=q), None)])

    def roundup(self, transfer_items: list[dict]) -> dict:
        with self._lock:
            if self._roundup and time.time() - self._roundup[0] < ROUNDUP_S:
                return self._roundup[1]
        out = build_roundup(transfer_items)
        if out.get("sentences"):
            with self._lock:
                self._roundup = (time.time(), out)
        return out


def build_roundup(items: list[dict], max_items: int = 25) -> dict:
    """A short cited summary. Every sentence must cite at least one real item, or it is dropped."""
    items = items[:max_items]
    if not items or not llm.available():
        return {"available": llm.available(), "sentences": [], "sources": []}
    listing = "\n".join(f"[{i + 1}] {it['source']}: {it['title']}. {it.get('summary', '')[:200]}" for i, it in enumerate(items))
    prompt = (
        "You write a short transfer-news roundup for a football analytics site. Use ONLY the numbered "
        "items below. Write 4 to 6 sentences as JSON {\"sentences\": [{\"text\": ..., \"cites\": [numbers]}]}. "
        "Each sentence must cite the item numbers it relies on. Report rumours as rumours and name the outlet. "
        "Do not add facts, fees or quotes that are not in the items.\n\n" + listing
    )
    try:
        raw = llm.generate_json(prompt).get("sentences", [])
    except Exception:
        return {"available": True, "sentences": [], "sources": [], "error": "The roundup couldn't be generated."}
    sentences = []
    for s in raw if isinstance(raw, list) else []:
        cites = [c for c in (s.get("cites") or []) if isinstance(c, int) and 1 <= c <= len(items)]
        if isinstance(s, dict) and s.get("text") and cites:
            sentences.append({"text": str(s["text"])[:400], "cites": sorted(set(cites))})
    used = sorted({c for s in sentences for c in s["cites"]})
    return {"available": True, "sentences": sentences,
            "sources": [{"n": n, **{k: items[n - 1][k] for k in ("title", "link", "source", "published")}} for n in used]}
