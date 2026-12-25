"""What a Chart Studio list can be narrowed by: season, Champions League, nationality, birth year, age and price.

read() takes those conditions out of a typed question and says which ones we can't answer, so a list never
claims to follow a condition it dropped. season_totals() and facts() supply the data behind them.
"""
from __future__ import annotations

import gzip
import json
import re
from functools import lru_cache

import pandas as pd

from api.store import FOTMOB_POSITIONS, search_key
from src.common import DATA_DIR

# country -> what its players are called, the form used in titles first
DEMONYMS = {
    "Spain": ["Spanish", "Spaniards", "Spaniard"], "France": ["French", "Frenchmen"], "England": ["English", "Englishmen"], "Germany": ["German", "Germans"],
    "Italy": ["Italian", "Italians"], "Brazil": ["Brazilian", "Brazilians"], "Netherlands": ["Dutch", "Dutchmen"],
    "Argentina": ["Argentine", "Argentines", "Argentinian", "Argentinians"], "Portugal": ["Portuguese"], "Belgium": ["Belgian", "Belgians"],
    "Denmark": ["Danish", "Danes"], "Morocco": ["Moroccan", "Moroccans"], "Ivory Coast": ["Ivorian", "Ivorians"], "Senegal": ["Senegalese"],
    "Switzerland": ["Swiss"], "Sweden": ["Swedish", "Swedes"], "Nigeria": ["Nigerian", "Nigerians"], "Croatia": ["Croatian", "Croatians", "Croats"],
    "Japan": ["Japanese"], "Norway": ["Norwegian", "Norwegians"], "Serbia": ["Serbian", "Serbians", "Serbs"], "Ghana": ["Ghanaian", "Ghanaians"],
    "Austria": ["Austrian", "Austrians"], "Uruguay": ["Uruguayan", "Uruguayans"], "Poland": ["Polish"],
    "United States": ["American", "Americans", "USMNT"], "Algeria": ["Algerian", "Algerians"], "Cameroon": ["Cameroonian", "Cameroonians"],
    "Colombia": ["Colombian", "Colombians"], "Scotland": ["Scottish", "Scots"], "Mali": ["Malian", "Malians"], "Czech Republic": ["Czech", "Czechs"],
    "Ireland": ["Irish", "Irishmen"], "Turkey": ["Turkish", "Turks"], "Wales": ["Welsh", "Welshmen"], "Greece": ["Greek", "Greeks"],
    "Georgia": ["Georgian", "Georgians"], "Ukraine": ["Ukrainian", "Ukrainians"], "Chile": ["Chilean", "Chileans"], "DR Congo": ["Congolese"],
    "Canada": ["Canadian", "Canadians"], "Slovakia": ["Slovakian", "Slovak", "Slovaks"], "Bosnia-Herzegovina": ["Bosnian", "Bosnians"],
    "Guinea": ["Guinean", "Guineans"], "Romania": ["Romanian", "Romanians"], "Ecuador": ["Ecuadorian", "Ecuadorians"], "Mexico": ["Mexican", "Mexicans"],
    "South Korea": ["South Korean", "South Koreans", "Korean", "Koreans"], "Albania": ["Albanian", "Albanians"], "Kosovo": ["Kosovan", "Kosovans"],
    "Northern Ireland": ["Northern Irish"], "Slovenia": ["Slovenian", "Slovenians"], "Australia": ["Australian", "Australians"],
    "Hungary": ["Hungarian", "Hungarians"], "Egypt": ["Egyptian", "Egyptians"], "Russia": ["Russian", "Russians"], "Iceland": ["Icelandic"],
    "Burkina Faso": ["Burkinabe"], "Bulgaria": ["Bulgarian", "Bulgarians"], "Finland": ["Finnish", "Finns"], "Paraguay": ["Paraguayan", "Paraguayans"],
    "Tunisia": ["Tunisian", "Tunisians"], "Angola": ["Angolan", "Angolans"], "Peru": ["Peruvian", "Peruvians"], "Venezuela": ["Venezuelan", "Venezuelans"],
    "Israel": ["Israeli", "Israelis"], "Jamaica": ["Jamaican", "Jamaicans"], "South Africa": ["South African", "South Africans"]}
COUNTRY_SPELLINGS = {"Türkiye": "Turkey", "Korea, South": "South Korea", "Cote d'Ivoire": "Ivory Coast", "USA": "United States", "Holland": "Netherlands",
                     "Bosnia": "Bosnia-Herzegovina", "Czechia": "Czech Republic", "the USA": "United States", "the United States": "United States",
                     "the Netherlands": "Netherlands", "America": "United States"}
_COUNTRIES = {search_key(k): v for k, v in [*((c, c) for c in DEMONYMS), *COUNTRY_SPELLINGS.items()]}
_PEOPLE = {w.lower(): c for c, words in DEMONYMS.items() for w in words}
HOME_LEAGUES = {"Spanish": "La Liga", "French": "Ligue 1", "English": "Premier League", "German": "Bundesliga", "Italian": "Serie A"}
_LEAGUE_NEXT = r"(?:league|top flight|first division|premier league|la ?liga|serie a|bundesliga|ligue 1)"

# Asked for often and not something a list here can follow: said out loud instead of dropped.
UNHELD = re.compile(
    r"\b(?:(?:in|at|during|of|over|for|from) )?(?:the )?(?:"
    r"(?:uefa )?(?:europa|conference|nations) league|club world cup|world cups?|euros?(?: 20\d\d)|the euros|copa america|afcon|africa cup of nations|olympics|"
    r"fa cup|efl cup|league cup|carabao cup|copa del rey|dfb[- ]pokal|coppa italia|coupe de france|internationals?|"
    r"(?:efl )?championship|league one|league two|eredivisie|liga portugal|primeira liga|mls|saudi pro league|saudi league|brasileirao|"
    r"(?:last|past|previous) (?:\d+|few|couple of|two|three|four|five|six|ten) (?:seasons|years|months|weeks|games|matches)|(?:this|last|past) (?:month|week)|"
    r"all[- ]time|decade|century|history|ever|"
    r"(?:since|after|before|until|between) (?:19|20)\d\d(?:[-/]\d\d)?(?: and (?:19|20)\d\d)?|"
    r"south americans?|africans?|asians?|scandinavians?|left[- ]footed|right[- ]footed|free agents?|out of contract|home[- ]?grown|academy)(?![\w-])", re.I)
UCL = re.compile(r"\b(?:(?:in|from|of) )?(?:the )?(?:uefa )?(?:champions league|ucl|champs league)\b", re.I)
_NUM = r"(€|£|\$|eur\s)?\s?(\d+(?:\.\d+)?)\s?(millions?|mill?|mn|m|billion|bn|k)?(?:\s?(euros?|pounds?|dollars?))?(?![\w%])"
_WORTH = r"(?:\b(?:that |who )?(?:are |is )?(worth|valued|priced|costing|cost)\s+(?:at )?)?"
_BELOW, _ABOVE = r"under|below|less than|cheaper than|up to|at most|maximum|max", r"over|above|more than|at least|minimum|min"
PRICE = re.compile(rf"{_WORTH}\b({_BELOW}|{_ABOVE})\s+{_NUM}", re.I)
PRICE_RANGE = re.compile(rf"{_WORTH}\b(?:between|from)?\s*{_NUM}\s?(?:and|to|-|–)\s?{_NUM}", re.I)
BORN = re.compile(r"\b(?:(?:who (?:are|were) )?born (?:(in|after|since|before) )?((?:19|20)\d\d)(?: or (later|earlier))?|((?:19|20)\d\d)[- ]born)\b", re.I)
SEASON = re.compile(r"\b(?:(?:in|from|for|during|of) )?(?:the )?(?:season )?(?:((?:19|20)\d\d)\s?[-/–]\s?((?:19|20)?\d\d)|(\d\d)\s?[-/–]\s?(\d\d))(?: season)?\b", re.I)
LAST_SEASON = re.compile(r"\b(?:(?:in|from|for|during) )?(?:the )?(?:(?:last|previous) (?:season|year)|(one|two|three|four|five|\d) (?:seasons|years) ago)\b(?:'s)?", re.I)
YEAR = re.compile(r"\b(?:in|of|from|for|during) ((?:19|20)\d\d)(?: season)?\b", re.I)
# "not at Barcelona", "non-English", "outside the Premier League": a list can't leave out, and dropping the word would draw the opposite
NEGATED = re.compile(r"\b(?:not|non|never|excluding|excludes?|except|outside|without|other than|apart from|aside from|(?:is|are|was|were|do|does|has|have)n['’]?t|"
                     r"(?:anyone|anybody|everyone|players?|all) but|former|ex)\b(?:[- ]+[\w'’-]+){0,3}", re.I)
_THINGS = r"(?:goals?|assists?|shots?|tackles?|interceptions?|clearances?|blocks?|saves?|clean sheets?|(?:yellow |red )?cards?|bookings?|passes|carries|dribbles?|games?|matches|appearances?|starts?|minutes|caps|trophies|xg|xa)"
# "10+ goals", "at least 5 assists": a bar to clear, not an age
AT_LEAST = re.compile(rf"\b(?:with |scored )?((?:(?:at least|at most|more than|less than|fewer than|over|under|exactly|minimum|min) \d+\+?|\d+ ?\+|\d+ or (?:more|fewer))) (?=(?:[a-z]+ )?{_THINGS}\b)", re.I)
_OLD = r"(?:[- ]?years?[- ]?olds?|[- ]?yos?)"
AGE_RANGE = re.compile(rf"\b(?:(aged?|ages) )?(?:between |from )?(\d\d) ?(?:and|to|-|–) ?(\d\d)\b({_OLD})?(?! ?(?:m|mil|million)\b)", re.I)
AGE = re.compile(rf"\b(?:aged?|ages) (\d\d)\b(?!\+| or )|\b(\d\d){_OLD}\b", re.I)
OLDER = re.compile(r"\b(?:over|older than|above|aged over)[ -](?:the age of )?(\d\d)s?\b|\b(?:aged? )?(\d\d)(?:\+| or (?:older|over))", re.I)
EXACT_PRICE = re.compile(rf"{_WORTH}\b(?:(?:around|about|roughly|exactly) )?{_NUM}", re.I)
_COUNT = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
CARDS = {"yellow_cards": r"yellow cards?|yellows|bookings?|booked|cautions?|cautioned", "red_cards": r"red cards?|sendings?[- ]off|sent off", "cards": r"(?<!report )(?<!score )cards?|carded|dirtiest"}


def span(season: str) -> str:
    """"2023-2024" -> "2023-24"."""
    return f"{season[:4]}-{season[-2:]}"


def season_files(ucl: bool = False) -> dict[str, str]:
    """season -> file name, newest first."""
    files = DATA_DIR.glob(f"fotmob_{'ucl_' if ucl else ''}[0-9][0-9][0-9][0-9].csv")
    codes = sorted((f.stem[-4:] for f in files), reverse=True)
    return {f"20{c[:2]}-20{c[2:]}": f"fotmob_{'ucl_' if ucl else ''}{c}.csv" for c in codes}


def _back(season: str, n: int) -> str:
    return f"{int(season[:4]) - n}-{int(season[-4:]) - n}"


def _millions(cur, num, unit, words) -> float:
    u = (unit or "").lower()
    return float(num) * (1000 if u in ("bn", "billion") else 0.001 if u == "k" else 1)


def read(text: str) -> dict:
    """{text: what is left, plus the conditions found: season, competition, country, born_from, born_to, max_value,
    min_value, over_age, under_age, left_out: phrases we understand but can't follow, notes}."""
    got = {"season": None, "competition": None, "country": None, "born_from": None, "born_to": None, "max_value": None, "min_value": None,
           "over_age": None, "under_age": None, "left_out": [], "notes": [], "cards": None, "league": None}

    def cut(pattern, act) -> None:
        nonlocal text
        text = re.sub(pattern, lambda m: " " if act(m) is not False else m.group(0), text)

    def money(cur, words):
        if (cur or "").strip() in ("£", "$") or re.match("pound|dollar", words or "", re.I):
            got["notes"].append("Our prices are in euros, so that amount was read as euros.")

    def price_range(m):
        worth, c1, n1, u1, w1, c2, n2, u2, w2 = m.groups()
        if not (worth or (c1 or "").strip() or (c2 or "").strip() or u1 or u2):
            return False
        got["min_value"], got["max_value"] = sorted([_millions(c1, n1, u1 or u2, w1), _millions(c2, n2, u2, w2)])
        money(c1 or c2, w1 or w2)

    def price(m):
        worth, way, cur, num, unit, words = m.groups()
        if not (worth or (cur or "").strip() or unit or words):
            return False                     # "under 23" is an age
        got["max_value" if re.fullmatch(_BELOW, way, re.I) else "min_value"] = _millions(cur, num, unit, words)
        money(cur, words)

    def born(m):
        when, year, later, dash = m.groups()
        y, when = int(year or dash), (when or "in").lower()
        got["born_from"] = y + 1 if when == "after" else None if when == "before" or later == "earlier" else y
        got["born_to"] = y - 1 if when == "before" else None if when in ("after", "since") or later == "later" else y

    def season(m):
        a, b = (m.group(1), m.group(2)) if m.group(1) else (f"20{m.group(3)}", m.group(4))
        if (int(a) + 1) % 100 != int(b[-2:]):
            return False
        got["season"] = f"{a}-{int(a) + 1}"

    def last(m):
        now = next(iter(season_files()), None)
        n = m.group(1)
        if now:
            got["season"] = _back(now, 1 if not n else _COUNT.get(n.lower()) or int(n))

    def year(m):
        y = int(m.group(1))
        got["season"] = f"{y - 1}-{y}"
        got["notes"].append(f"Read {y} as the season that ended that year, {span(got['season'])}.")

    def country(m):
        got["country"] = _PEOPLE.get(m.group(1).lower())

    def home(m):
        got["league"] = HOME_LEAGUES[m.group(1).title()]

    def comes_from(m):
        got["country"] = _COUNTRIES[search_key(m.group(1))]

    def ages(m):
        low, high = sorted((int(m.group(2)), int(m.group(3))))
        if not (15 <= low and high <= 45) or not (m.group(1) or m.group(4) or re.search(r"between", m.group(0), re.I)):
            return False
        got.update(over_age=float(low), under_age=float(high + 1))

    def older(m):
        n = int(m.group(1) or m.group(2))
        got.update(over_age=float(n)) if 15 <= n <= 45 else got["left_out"].append(m.group(0).strip())

    def about(m):
        worth, cur, num, unit, words = m.groups()
        if not ((cur or "").strip() or unit or words):
            return False
        v = _millions(cur, num, unit, words)
        got.update(min_value=round(v * 0.9, 3), max_value=round(v * 1.1, 3))
        got["notes"].append("Read that price as roughly, within 10% either way.")
        money(cur, words)

    cut(AT_LEAST, lambda m: got["left_out"].append(f"'{m.group(1)}'"))
    cut(BORN, born)
    cut(PRICE_RANGE, price_range)
    cut(PRICE, price)
    if got["max_value"] is None and got["min_value"] is None:
        cut(EXACT_PRICE, about)
    cut(AGE_RANGE, ages)                       # before seasons: "aged 22-23"
    cut(AGE, lambda m: got.update(over_age=float(m.group(1) or m.group(2)), under_age=float(m.group(1) or m.group(2)) + 1))
    cut(SEASON, season)
    if not got["season"]:
        cut(LAST_SEASON, last)
    cut(UNHELD, lambda m: got["left_out"].append(re.sub(r"^(?:in|at|during|of|over|for|from) (?=\w)", "", " ".join(m.group(0).split()), flags=re.I)))
    if not got["season"]:
        cut(YEAR, year)
    cut(UCL, lambda m: got.update(competition="ucl"))
    cut(re.compile(rf"\b({'|'.join(HOME_LEAGUES)}) (?:league|top flight|first division)\b(?! 1)", re.I), home)
    text = re.sub(rf"\benglish (?=premier league)|\b({'|'.join(HOME_LEAGUES)}) (?={_LEAGUE_NEXT}\b)", " ", text, flags=re.I)      # just the league's name
    names = "|".join(re.escape(w) for w in sorted(_PEOPLE, key=len, reverse=True))
    cut(re.compile(rf"\b({names})\b(?! {_LEAGUE_NEXT})", re.I), country)
    places = "|".join(re.escape(w) for w in sorted([*DEMONYMS, *COUNTRY_SPELLINGS], key=len, reverse=True))
    cut(re.compile(rf"\b(?:from|born in) ({places})\b", re.I), comes_from)
    cut(OLDER, older)
    for stat, words in CARDS.items():
        cut(re.compile(rf"\b(?:{words})\b", re.I), lambda m, s=stat: got.update(cards=got["cards"] or s))
    return {"text": text, **got}


# ---------------------------------------------------------------- season totals
# what a season file holds, as whole numbers unless noted: id -> (its column, what it is)
TOTALS = {"goals": ("goals", "goals"), "assists": ("assists", "assists"), "g_plus_a": ("g_plus_a", "goals + assists"),
          "xg": ("xG", "expected goals"), "xa": ("xA", "expected assists"), "yellow_cards": ("yellow_cards", "yellow cards"),
          "red_cards": ("red_cards", "red cards"), "cards": ("cards", "yellow and red cards"), "shots": ("shots", "shots"),
          "shots_on_target": ("shots_on_target", "shots on target"), "tackles": ("tackles", "tackles"), "interceptions": ("interceptions", "interceptions"),
          "clearances": ("clearances", "clearances"), "blocks": ("blocks", "shots blocked"), "saves": ("saves", "saves"),
          "clean_sheets": ("clean_sheets", "clean sheets"), "dribbles": ("dribbles_won", "dribbles completed"), "chances": ("key_passes", "chances created"),
          "passes": ("passes", "passes completed"), "long_passes": ("long_passes", "long passes"), "recoveries": ("recoveries", "balls won back"),
          "high_wins": ("poss_won_final_third", "balls won high up"), "over_xg": ("over_xg", "goals above expected"), "goals_prevented": ("goals_prevented", "goals prevented")}
DECIMAL_TOTALS = {"xg", "xa", "goals_prevented", "over_xg"}
KEEPER_TOTALS = {"saves", "clean_sheets", "goals_prevented"}


@lru_cache(maxsize=8)
def _file(name: str, mtime: float) -> pd.DataFrame:
    df = pd.read_csv(DATA_DIR / name)
    num = lambda c: pd.to_numeric(df[c], errors="coerce")      # noqa: E731
    if {"goals", "assists"} <= set(df):
        df["g_plus_a"] = num("goals").fillna(0) + num("assists").fillna(0)
    if {"goals", "xG"} <= set(df):
        df["over_xg"] = num("goals") - num("xG")
    if {"yellow_cards", "red_cards"} <= set(df):
        df["cards"] = num("yellow_cards").fillna(0) + num("red_cards").fillna(0)
    return df


def season_totals(season: str, ucl: bool = False) -> pd.DataFrame | None:
    """One season as FotMob has it, a row per player and league; None when we don't hold it."""
    name = season_files(ucl).get(season)
    return _file(name, (DATA_DIR / name).stat().st_mtime).copy() if name else None


def recorded_from(stat: str, ucl: bool = False) -> list[str]:
    """The seasons a stat is recorded in, newest first."""
    out = []
    for s in season_files(ucl):
        df = season_totals(s, ucl)
        if TOTALS[stat][0] in df and pd.to_numeric(df[TOTALS[stat][0]], errors="coerce").gt(0).any():
            out.append(s)
    return out


# ---------------------------------------------------------------- who the players are
@lru_cache(maxsize=2)
def _facts(stamp: tuple) -> tuple[pd.DataFrame, dict]:
    rows = {}
    path = DATA_DIR / "game_players.json.gz"
    if path.exists():
        with gzip.open(path, "rt", encoding="utf-8") as f:
            for i, p in json.load(f).items():
                rows[float(i)] = {"name": p.get("name"), "born": p.get("dob"), "country": COUNTRY_SPELLINGS.get(p.get("country"), p.get("country")),
                                  "position": None, "side": None, "contract": None, "letter": {"GK": "GK", "DEF": "D", "MID": "M", "FWD": "F"}.get(p.get("group"))}
    path = DATA_DIR / "fotmob_values.csv"
    if path.exists():
        for r in pd.read_csv(path).drop_duplicates("fotmob_id").itertuples():
            had = rows.setdefault(float(r.fotmob_id), {"name": r.name, "born": None, "country": None, "letter": None, "side": None, "contract": None})
            had["born"] = had["born"] or (r.date_of_birth if isinstance(r.date_of_birth, str) else None)
            had["position"] = FOTMOB_POSITIONS.get(r.sub_position)
            had["side"] = str(r.sub_position).split("-")[0].split()[0] if re.match("(Left|Right)[- ]", str(r.sub_position)) else None
            ends = getattr(r, "contract_expiration_date", None)
            had["contract"] = float(ends[:4]) if isinstance(ends, str) and ends[:4].isdigit() else None
    df = pd.DataFrame.from_dict(rows, orient="index", columns=["name", "born", "country", "position", "letter", "side", "contract"])
    df["born"] = pd.to_datetime(df["born"], errors="coerce")
    keys = df["name"].map(search_key)
    once = ~keys.duplicated(keep=False)
    return df, dict(zip(keys[once], df.index[once]))


def facts(ids: pd.Series, names: pd.Series) -> pd.DataFrame:
    """Birth date, nationality, position, side and the year the contract ends, for FotMob ids, or for a name only one player has."""
    stamp = tuple((DATA_DIR / f).stat().st_mtime if (DATA_DIR / f).exists() else 0 for f in ("game_players.json.gz", "fotmob_values.csv"))
    df, by_name = _facts(stamp)
    ids = pd.to_numeric(ids, errors="coerce")
    ids = ids.where(ids.notna(), names.map(lambda n: by_name.get(search_key(n))))
    out = df.reindex(pd.to_numeric(ids, errors="coerce"))
    out.index = names.index
    return out
