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

from api import guard, llm
from api.store import search_key
from src.common import canon_club, club_aliases, name_key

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
RETRY_S = 2 * 60              # after a feed failed: soon enough to recover, and nobody else waits for it meanwhile
ROUNDUP_S = 6 * 3600
ROUNDUP_TIMEOUT_MS = 30_000    # it is written once for everyone and the page shows the news meanwhile
ROUNDUP_RETRY_S = 10 * 60      # after a failed one: every try counts towards the free limit
MAX_FEED = 5_000_000           # bytes
SEARCHES = 60                  # player searches on Google News a minute, for all visitors together, so it doesn't shut us out
MAX_FEEDS = 500                # kept in memory; the oldest go first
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
        if not title or not link.startswith(("https://", "http://")):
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


def _plain(text: str) -> str:
    """A text as space-padded search words; "Saka's" counts as "Saka"."""
    key = search_key(re.sub(r"['’]s\b", "", text))
    return f" {key} "


def tag_players(items: list[dict], names: list[str] | dict[str, list[str]]) -> list[dict]:
    """Add `players`: StatTrick players named in the title or summary. `names` may be store.names, a player's every
    spelling, so "Vinicius Jr" is Vinicius Júnior. A name of one word is too loose to go by, and so is one that two
    players share."""
    spellings = names if isinstance(names, dict) else {n: [n] for n in names}
    owners: dict[str, set[str]] = {}
    for n, known in spellings.items():
        for k in {search_key(x) for x in known}:
            if len(k.split()) >= 2:
                owners.setdefault(k, set()).add(n)
    keys = [(next(iter(who)), f" {k} ") for k, who in owners.items() if len(who) == 1]
    for it in items:
        text = _plain(f"{it['title']} . {it.get('summary', '')}")
        it["players"] = list(dict.fromkeys(n for n, k in keys if k in text))
    return items


WORD_RE = re.compile(r"[^\W_]+(?:[-'’.][^\W_]+)*")
# Sites that keep a page per player: these are not stories, and Google dates them by their last refresh.
PROFILE_PAGE = re.compile(r"\b(stats, goals|player profile|goals and injuries|transfer history|detailed stats|match cent(?:re|er)|stats \d\d/\d\d)\b", re.I)
JOINS = re.compile(r"\b(?:signs? for|joins?|completes? (?:his )?(?:move|transfer|switch) to|(?:move|transfer|switch) to) (.+)", re.I)


def _club_keys(clubs: list[str]) -> list[str]:
    """Every way to write these clubs: a headline says PSG, our data Paris Saint-Germain."""
    other = club_aliases()
    return list(dict.fromkeys(k for c in clubs for k in (search_key(c), search_key(canon_club(c)), *other.get(canon_club(c), [])) if k))


def names_player(item: dict, names: list[str], clubs: list[str], shared: bool = False) -> bool:
    """Is this story about the player? A full name of two words or more is enough. One word ("Beto", or a surname) also
    fits namesakes, so there no other name may be attached: "Beto Avila" and "Zé Beto" are other people. In A Headline
    Like This every word looks like a name, so a one-word name needs a club of theirs in it. shared: another player of ours has the same name, so a club is needed too."""
    keys = [search_key(n) for n in names]
    full = {k for k in keys if len(k.split()) >= 2}
    # headlines say "Courtois", but "Vinicius" and "Bernardo": the last word there is Júnior or Silva
    usual = {k.split()[0 if k.split()[-1] in ("junior", "jr", "santos", "silva") else -1] for k in full}
    short = {k for k in keys if k and " " not in k} | {w for w in usual if len(w) > 3}
    own = {w for k in full for w in k.split()}
    text = f"{item['title']} . {item.get('summary', '')}"
    plain = _plain(text)
    if any(f" {k} " in plain for k in full):
        return True
    at_club = any(f" {k} " in plain for k in _club_keys(clubs))
    if shared and not at_club:
        return False
    words = list(WORD_RE.finditer(text))
    named = lambda w: w.group(0)[:1].isupper()      # noqa: E731
    title = list(WORD_RE.finditer(item["title"]))
    shouted = sum(map(named, title)) > 0.6 * len(title)
    for i, w in enumerate(words):
        if re.sub(r"s$", "", search_key(w.group(0))) not in short and search_key(w.group(0)) not in short:
            continue
        gap = lambda a, b: text[a.end():b.start()]      # noqa: E731
        before = words[i - 1] if i and gap(words[i - 1], w) == " " else None
        after = words[i + 1] if i + 1 < len(words) and gap(w, words[i + 1]) == " " else None
        known = lambda x: search_key(x.group(0)) in own or x.group(0).endswith(("'s", "’s")) or any(search_key(x.group(0)) in search_key(c).split() for c in clubs)      # noqa: E731
        if (shouted and (at_club or full)) or not any(x is not None and named(x) and len(x.group(0)) > 1 and not known(x) and x.group(0).lower() not in COMMON for x in (before, after)):
            return True
    return False


COMMON = {"the", "a", "is", "was", "and", "for", "to", "in", "on", "how", "why", "will", "can", "has", "confirmed", "official", "exclusive", "striker", "goalkeeper",
          "midfielder", "defender", "winger", "forward", "captain", "star", "premier", "champions", "serie", "report", "watch", "when", "what", "as", "but", "with", "if"}


def is_old_page(item: dict, names: list[str], clubs: list[str]) -> bool:
    """A profile page, or the announcement of a move the player made in an earlier season, which Google
    keeps giving a fresh date ("CONFIRMED: Thibaut Courtois signs for Real Madrid", December 2026).
    clubs: where the player was before this season began, their present club included if they already played there."""
    title = search_key(item["title"])
    if PROFILE_PAGE.search(item["title"]) or ("transfermarkt" in item.get("source", "").lower() and len(title.split()) <= max(len(search_key(n).split()) for n in names) + 1):
        return True
    m = JOINS.search(item["title"])
    return bool(m) and any(re.match(rf"{re.escape(k)}\b", search_key(m.group(1))) for k in _club_keys(clubs))


def dedupe(items: list[dict]) -> list[dict]:
    seen, out = set(), []
    for it in sorted(items, key=lambda i: i.get("published") or "", reverse=True):
        k = name_key(it["title"])[:80]
        if k not in seen:
            seen.add(k)
            out.append(it)
    return out


class Busy(Exception):
    """Too many searches in the last minute."""


class NewsCache:
    def __init__(self, fetch=None):
        self._fetch = fetch or self._http
        self._lock = threading.Lock()
        self._feeds: dict[str, tuple[float, list[dict]]] = {}
        self._writing = threading.Lock()
        self._google = guard.Breaker(fails=3, rest=RETRY_S)          # every player is a feed of its own there
        self._searches: dict[str, list[float]] = {}
        self._roundup: tuple[float, dict] | None = None

    @staticmethod
    def _http(url: str) -> str:
        with requests.get(url, headers=UA, timeout=TIMEOUT_S, stream=True) as r:
            r.raise_for_status()
            body = bytearray()
            for part in r.iter_content(65536):
                body += part
                if len(body) > MAX_FEED:
                    raise ValueError("Feed too long")
            return body.decode(r.encoding or "utf-8", errors="replace")

    def _get(self, key: str, url: str, outlet: str | None) -> list[dict]:
        with self._lock:
            hit = self._feeds.get(key)
            if hit and time.time() - hit[0] < REFRESH_S:
                return hit[1]
        searched, at = outlet is None, time.time()
        if searched and not self._google.closed():
            return hit[1] if hit else []
        try:
            items = parse_feed(self._fetch(url), outlet)
            items = [it for it in items if is_soccer(it, searched=searched)]
            if searched:
                self._google.worked()
        except Exception:                      # one dead feed must not break the page
            items, at = hit[1] if hit else [], time.time() - REFRESH_S + RETRY_S
            if searched:
                self._google.failed()
        with self._lock:
            self._feeds.pop(key, None)                 # so the dict stays in the order of fetching
            self._feeds[key] = (at, items)
            while len(self._feeds) > MAX_FEEDS:
                del self._feeds[next(iter(self._feeds))]
        return items

    def general(self) -> list[dict]:
        items = []
        for outlet, url in FEEDS.items():
            items += [dict(i) for i in self._get(outlet, url, outlet)]
        q = urllib.parse.quote(TRANSFER_QUERY)
        items += [dict(i) for i in self._get("google:transfers", GOOGLE_NEWS.format(q=q), None)]
        return dedupe(items)

    def player(self, name: str, club: str | None = None, spellings: list[str] | None = None, before: list[str] | None = None) -> list[dict]:
        """Stories about one player. spellings: other names they go by; before: the clubs they had in earlier seasons."""
        bare = re.sub(r" \(.*", "", name)        # "Vitinha (Genoa)" and "Vitinha (Paris Saint-Germain)" are both Vitinha in the papers
        q = urllib.parse.quote(_player_query(bare, club))
        key = f"google:{name_key(name)}"
        hit = self._feeds.get(key)
        if (hit is None or time.time() - hit[0] >= REFRESH_S) and guard.too_many(self._searches, "all", SEARCHES, 60):
            raise Busy("Too many people are reading the news right now. Try again in a minute.")
        items = [dict(i) for i in self._get(key, GOOGLE_NEWS.format(q=q), None)]
        names = list(dict.fromkeys([bare, *(s for s in spellings or [] if bare == name or not s.startswith(search_key(bare) + " "))]))
        clubs = [club] if club and bare != name else list(dict.fromkeys([*([club] if club else []), *(before or [])]))
        return dedupe([i for i in items if names_player(i, names, clubs, shared=bare != name) and not is_old_page(i, names, before or [])])

    def roundup(self, transfer_items: list[dict]) -> dict:
        if not transfer_items or not llm.available():
            return build_roundup(transfer_items)
        with self._writing:                            # one at a time: the others wait and get the same one
            if self._roundup and time.time() - self._roundup[0] < (ROUNDUP_S if self._roundup[1].get("sentences") else ROUNDUP_RETRY_S):
                return self._roundup[1]
            out = build_roundup(transfer_items)
            self._roundup = (time.time(), out)
            return out


ENOUGH_NAMED = 4


def tell_who(items: list[dict]) -> list[dict]:
    """Without the teasers that keep the player's name for the click ("Tottenham decide on move with £83.8m answer").
    tag_players only knows our own players, so on a quiet day with few of those everything stays."""
    named = [it for it in items if it.get("players")]
    return named if len(named) >= ENOUGH_NAMED else items


def build_roundup(items: list[dict], max_items: int = 25) -> dict:
    """A short cited summary. Every sentence must cite at least one real item, or it is dropped."""
    if any("players" in it for it in items):
        items = tell_who(items)
    items = items[:max_items]
    if not items or not llm.available():
        return {"available": llm.available(), "sentences": [], "sources": []}
    listing = "\n".join(f"[{i + 1}] {it['source']}: {it['title']}. {it.get('summary', '')[:200]}" for i, it in enumerate(items))
    prompt = (
        "You write a short transfer-news roundup for a football analytics site. Use ONLY the numbered "
        "items below. Write 4 to 6 sentences as JSON {\"sentences\": [{\"text\": ..., \"cites\": [numbers]}]}. "
        "Each sentence must cite the item numbers it relies on. Report rumours as rumours and name the outlet. "
        "Do not add facts, fees or quotes that are not in the items. Every sentence must name the player it is about: "
        "skip an item that only hints at one (\"a key target\", \"with an £80m answer\").\n\n" + listing
    )
    try:
        raw = llm.generate_json(prompt, timeout_ms=ROUNDUP_TIMEOUT_MS).get("sentences", [])
    except Exception as e:                    # noqa: BLE001
        llm.log.warning("No roundup: %s", type(e).__name__)
        return {"available": True, "sentences": [], "sources": [], "error": "The roundup couldn't be generated."}
    sentences = []
    for s in raw if isinstance(raw, list) else []:
        cites = [c for c in (s.get("cites") or []) if isinstance(c, int) and 1 <= c <= len(items)]
        if isinstance(s, dict) and s.get("text") and cites:
            sentences.append({"text": str(s["text"])[:400], "cites": sorted(set(cites))})
    used = sorted({c for s in sentences for c in s["cites"]})
    return {"available": True, "sentences": sentences,
            "sources": [{"n": n, **{k: items[n - 1][k] for k in ("title", "link", "source", "published")}} for n in used]}
