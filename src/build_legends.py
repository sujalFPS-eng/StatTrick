"""Careers of players from the past, for the games. Run by hand when the list changes; the pipeline never runs it.

Our own data starts with players who were active around 2015. Pelé, Maradona or Zidane come from Wikidata
(CC0, free to use): clubs with years, games and goals, national team, birth date, height and position.
The same source gives today's veterans their clubs from before 2015, which FotMob's price history lacks.

To add a legend: put the name and the Wikidata id (the Q number in the page's address) in data/legends.csv, star = 1
for a household name, and run this file. It says which clubs still need a name in data/legend_clubs.json.

Inputs   data/legends.csv        name, wikidata_id, fotmob_id (veterans still in our own data), star
         data/legend_clubs.json  Wikidata id -> club name as the games write it; null = not a senior club
Output   data/game_legends.json.gz

Needs pyarrow and requests, which the pipeline doesn't install. The claims are read from a copy of Wikidata on Hugging
Face, only the parts that hold our players (about a minute).

Usage:  python src/build_legends.py [--cached claims.parquet]
"""
from __future__ import annotations

import bisect
import csv
import io
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.build_game import LEGENDS, write_gz
from src.common import DATA_DIR, read_json

LIST = DATA_DIR / "legends.csv"
CLUBS = DATA_DIR / "legend_clubs.json"

SOURCE = "https://huggingface.co/datasets/permutans/wikidata-claims/resolve/main/all/part-{:02d}-of-86.parquet"
PARTS = 86
WANTED = ["P54", "P569", "P27", "P413", "P2048"]                          # teams, born, citizen of, position, height
COLUMNS = ["id", "property", "datavalue", "rank", "qualifiers"]

GROUPS = {"Q201330": "GK", "Q268258": "DEF", "Q90173132": "DEF", "Q336286": "DEF", "Q1489923": "DEF", "Q193592": "MID", "Q90326494": "MID", "Q18691898": "MID",
          "Q6008848": "MID", "Q114358125": "MID", "Q114358123": "MID", "Q280658": "FWD", "Q9731197": "FWD", "Q1642283": "FWD", "Q8025128": "FWD", "Q11681748": "FWD",
          "Q114358150": "FWD", "Q114358158": "FWD", "Q6037916": "FWD", "Q2827965": "FWD"}
# National teams, with the country spelled as our own data spells it
NATIONS = {"Q47762": "England", "Q47774": "France", "Q676899": "Italy", "Q42267": "Spain", "Q43310": "Germany", "Q83459": "Brazil", "Q79800": "Argentina", "Q47050": "Netherlands",
           "Q267245": "Portugal", "Q166776": "Belgium", "Q212564": "Colombia", "Q134479": "Croatia", "Q131785": "Denmark", "Q180857": "Wales", "Q172014": "Ghana", "Q483868": "Czech Republic",
           "Q181930": "Nigeria", "Q163547": "Ireland", "Q34044": "Scotland", "Q188363": "Yugoslavia", "Q166196": "Poland", "Q182740": "Serbia", "Q1131732": "Serbia", "Q164089": "Mexico",
           "Q165141": "Switzerland", "Q134916": "Uruguay", "Q483856": "Turkey", "Q175145": "Cote d'Ivoire", "Q172025": "Chile", "Q160826": "Sweden", "Q170566": "Japan", "Q726080": "Russia",
           "Q175309": "Cameroon", "Q28089": "Egypt", "Q172020": "Paraguay", "Q181903": "Algeria", "Q182072": "Czech Republic", "Q268208": "Australia", "Q190978": "Northern Ireland",
           "Q189275": "Soviet Union", "Q134925": "Greece", "Q184387": "Norway", "Q168397": "Romania", "Q170561": "Hungary", "Q212166": "Peru", "Q207337": "Morocco", "Q186262": "Albania",
           "Q189018": "Montenegro", "Q180845": "Bulgaria", "Q172221": "Slovenia", "Q186532": "Finland", "Q174512": "Slovakia", "Q164134": "United States", "Q543842": "Korea, South",
           "Q270080": "DR Congo", "Q181190": "Bosnia-Herzegovina", "Q113143": "Kosovo", "Q184602": "Iran", "Q192149": "Trinidad and Tobago", "Q211733": "Mali", "Q194387": "Costa Rica",
           "Q170327": "South Africa", "Q207441": "Senegal", "Q152424": "Germany", "Q163534": "Austria", "Q191595": "Togo", "Q387301": "Liberia", "Q987584": "Ecuador", "Q327769": "Suriname",
           "Q189198": "Iceland", "Q186252": "Belarus", "Q183326": "Armenia", "Q188568": "North Macedonia", "Q170403": "Ukraine", "Q235416": "Gabon", "Q189948": "Central African Republic",
           "Q175315": "New Zealand"}
# Won by the squad, not only by those who played. Players in our own data have their trophies from FotMob instead.
WORLD_CUP = {1958: "Pelé, Garrincha", 1962: "Pelé, Garrincha", 1966: "Bobby Charlton, Bobby Moore, Gordon Banks, Geoff Hurst, Alan Ball, Nobby Stiles, Roger Hunt, Jimmy Greaves",
             1970: "Pelé, Jairzinho, Rivellino, Tostão", 1974: "Franz Beckenbauer, Gerd Müller, Paul Breitner, Sepp Maier, Wolfgang Overath, Günter Netzer",
             1978: "Mario Kempes, Daniel Passarella, Osvaldo Ardiles", 1982: "Dino Zoff, Paolo Rossi, Marco Tardelli, Gaetano Scirea, Giuseppe Bergomi, Franco Baresi",
             1986: "Diego Maradona, Jorge Valdano, Daniel Passarella",
             1990: "Lothar Matthäus, Jürgen Klinsmann, Andreas Brehme, Rudi Völler, Thomas Häßler, Karl-Heinz Riedle, Andreas Möller, Stefan Reuter",
             1994: "Romário, Bebeto, Dunga, Taffarel, Cafu, Ronaldo",
             1998: "Zinedine Zidane, Thierry Henry, Patrick Vieira, Robert Pirès, Emmanuel Petit, David Trezeguet, Marcel Desailly, Laurent Blanc, Lilian Thuram, "
                   "Bixente Lizarazu, Didier Deschamps, Youri Djorkaeff, Christophe Dugarry, Fabien Barthez",
             2002: "Ronaldo, Ronaldinho, Rivaldo, Cafu, Roberto Carlos, Dida, Lúcio, Kaká, Gilberto Silva",
             2006: "Andrea Pirlo, Gennaro Gattuso, Filippo Inzaghi, Alessandro Del Piero, Gianluigi Buffon, Mauro Camoranesi, Gianluca Zambrotta, Fabio Cannavaro, Marco Materazzi, "
                   "Francesco Totti, Daniele De Rossi, Simone Perrotta, Luca Toni, Alberto Gilardino, Alessandro Nesta, Andrea Barzagli",
             2010: "Iker Casillas, Sergio Ramos, Xabi Alonso, Álvaro Arbeloa, Xavi, Andrés Iniesta, Carles Puyol, Víctor Valdés, Sergio Busquets, Gerard Piqué, Pedro, David Villa, "
                   "Cesc Fàbregas, Fernando Torres, Fernando Llorente, Juan Mata, Pepe Reina, Jesús Navas, Javi Martínez, David Silva",
             2014: "Miroslav Klose, Bastian Schweinsteiger, Philipp Lahm, Jérôme Boateng, Mesut Özil, Sami Khedira, Toni Kroos, Mario Götze, Mats Hummels, Roman Weidenfeller, "
                   "Per Mertesacker, Lukas Podolski",
             2018: "N'Golo Kanté, Paul Pogba, Hugo Lloris, Blaise Matuidi, Raphaël Varane, Olivier Giroud, Steve Mandanda", 2022: "Lionel Messi, Ángel Di María"}
BALLON_DOR = ("Stanley Matthews, Alfredo Di Stéfano, Raymond Kopa, Luis Suárez, Josef Masopust, Lev Yashin, Denis Law, Eusébio, Bobby Charlton, George Best, Gianni Rivera, "
              "Gerd Müller, Johan Cruyff, Franz Beckenbauer, Oleg Blokhin, Allan Simonsen, Kevin Keegan, Karl-Heinz Rummenigge, Paolo Rossi, Michel Platini, Ruud Gullit, "
              "Marco van Basten, Lothar Matthäus, Jean-Pierre Papin, Roberto Baggio, Hristo Stoichkov, George Weah, Matthias Sammer, Ronaldo, Zinedine Zidane, Rivaldo, Luís Figo, "
              "Michael Owen, Pavel Nedvěd, Andriy Shevchenko, Ronaldinho, Fabio Cannavaro, Kaká, Cristiano Ronaldo, Lionel Messi, Luka Modrić, Karim Benzema, Rodri, Ousmane Dembélé, Harry Kane").split(", ")
# Where the years alone can't say who was there for the final, or Wikidata has no answer
FINALS = {True: "Didier Drogba, Nicolas Anelka, Peter Schmeichel, Gianluca Vialli, Fabrizio Ravanelli, Paolo Rossi, Marco Tardelli, Zbigniew Boniek, Paul Breitner, Salomon Kalou, "
                "Ángel Di María, Rivaldo, Henrik Larsson, Ricardo Carvalho, Paulo Futre, Karl-Heinz Riedle, Francesco Toldo, Mario Balotelli, Mario Gómez, Mark van Bommel, "
                "Robert Prosinečki, Vladimír Šmicer, Raul Meireles, Jean-Pierre Papin, Kevin Keegan, Ricardo Quaresma, Santiago Cañizares, Gary Cahill, "
                "Roberto Carlos, Olivier Giroud, Michael Essien, Philippe Coutinho, Claudio Pizarro, Eiður Guðjohnsen, Abedi Pele, Alberto Moreno, Alexander Hleb, "
                "Anatoliy Tymoshchuk, Aymeric Laporte, Brian Laudrup, Louis Saha, Milan Baroš",
          False: "Mario Götze, Lilian Thuram, Patrick Vieira, Cesc Fàbregas, Romário, Ronaldo, Gianluca Zambrotta, Nuri Şahin, Peter Crouch, Alexis Sánchez, Dimitar Berbatov, "
                 "Arda Turan, Pepe Reina, Zé Roberto, Jimmy Greaves, Christian Vieri, Javier Saviola, Alexandre Pato, Diego, Alou Diarra, Pierre-Emerick Aubameyang, "
                 "Davide Zappacosta, Emerson, Hélder Postiga, Javier Hernández, Lassana Diarra, Luís Fabiano, Michy Batshuayi, Niko Kovač, Oscar, Paolo Di Canio, Paolo Montero, "
                 "Robert Jarni, Roberto Gagliardini, Ross Barkley, Rüştü Reçber"}
# Wikidata gives no usable birthday
BORN = {"Ricardo Quaresma": "1983-09-26"}
COUNTRY = {"Bojan Krkić": "Spain", "Mikel Arteta": "Spain", "Paolo Di Canio": "Italy", "Grant Holt": "England"}
GROUP = {"Lionel Messi": "FWD", "Pelé": "FWD", "Johan Cruyff": "FWD", "Wayne Rooney": "FWD", "Arjen Robben": "FWD", "Javier Zanetti": "DEF", "Francesco Totti": "FWD", "Yaya Touré": "MID",
         "Ryan Giggs": "MID", "Lothar Matthäus": "MID", "Lorenzo Insigne": "FWD", "Marc Overmars": "FWD", "Radja Nainggolan": "MID"}
# European Cup and Champions League, by the year of the final
EUROPE = {y: c for c, ys in {
    "Real Madrid": "1956 1957 1958 1959 1960 1966 1998 2000 2002 2014 2016 2017 2018 2022 2024", "Benfica": "1961 1962", "Milan": "1963 1969 1989 1990 1994 2003 2007", "Inter": "1964 1965 2010",
    "Celtic": "1967", "Manchester United": "1968 1999 2008", "Feyenoord": "1970", "Ajax": "1971 1972 1973 1995", "Bayern München": "1974 1975 1976 2001 2013 2020",
    "Liverpool": "1977 1978 1981 1984 2005 2019", "Nottingham Forest": "1979 1980", "Aston Villa": "1982", "Hamburger SV": "1983", "Juventus": "1985 1996", "FCSB": "1986",
    "FC Porto": "1987 2004", "PSV Eindhoven": "1988", "FK Crvena Zvezda": "1991", "Barcelona": "1992 2006 2009 2011 2015", "Marseille": "1993", "Borussia Dortmund": "1997",
    "Chelsea": "2012 2021", "Manchester City": "2023", "Paris Saint-Germain": "2025 2026"}.items() for y in map(int, ys.split())}


# ---------------------------------------------------------------------------- reading
class Remote(io.RawIOBase):
    """A file on the web that parquet can jump around in."""
    def __init__(self, session, url: str = "", like: "Remote | None" = None):
        super().__init__()
        self.s, self.at = session, 0
        if like:
            self.url, self.size = like.url, like.size
        else:
            r = session.get(url, headers={"Range": "bytes=0-3"}, timeout=60)
            r.raise_for_status()
            self.url, self.size = r.url, int(r.headers["Content-Range"].split("/")[1])

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.at

    def seek(self, offset, whence=0):
        self.at = (0, self.at, self.size)[whence] + offset
        return self.at

    def read(self, n=-1):
        n = self.size - self.at if n < 0 else n
        if not n:
            return b""
        r = self.s.get(self.url, headers={"Range": f"bytes={self.at}-{self.at + n - 1}"}, timeout=120)
        r.raise_for_status()
        self.at += len(r.content)
        return r.content


def fetch(ids: set[str]) -> list[dict]:
    """Every statement we want about these people. The files are sorted by id, so only a few parts are read."""
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    import requests
    s = requests.Session()
    s.mount("https://", requests.adapters.HTTPAdapter(pool_maxsize=32, max_retries=4))
    wanted, people = sorted(ids), pa.array(sorted(ids))

    def plan(i: int):
        f = Remote(s, SOURCE.format(i))
        meta = pq.ParquetFile(f).metadata
        spans = [(meta.row_group(g).column(0).statistics.min, meta.row_group(g).column(0).statistics.max) for g in range(meta.num_row_groups)]
        return [(f, meta, g) for g, (a, b) in enumerate(spans) if (k := bisect.bisect_left(wanted, a)) < len(wanted) and wanted[k] <= b]

    def part(job):
        f, meta, g = job
        t = pq.ParquetFile(Remote(s, like=f), metadata=meta, pre_buffer=True).read_row_group(g, columns=COLUMNS)
        return t.filter(pc.and_(pc.is_in(t["id"], value_set=people), pc.is_in(t["property"], value_set=pa.array(WANTED))))
    with ThreadPoolExecutor(6) as ex:
        jobs = [j for js in ex.map(plan, range(PARTS)) for j in js]
    with ThreadPoolExecutor(16) as ex:
        return pa.concat_tables(ex.map(part, jobs)).to_pylist()


# ---------------------------------------------------------------------------- one career
def day(v: dict | None) -> str | None:
    """'2003-07' or '2003': what is known. Wikidata writes an unknown month as 00, or as the first of January."""
    if not v or not v.get("time"):
        return None
    y, m = v["time"][1:5], v["time"][6:8]
    return y if m == "00" or v["time"][6:11] == "01-01" else f"{y}-{m}"


def stint(row: dict) -> dict:
    q = {x["key"]: [s["datavalue"] for s in x["value"] if s["datavalue"]] for x in row["qualifiers"] or []}
    first = lambda p: (q.get(p) or [None])[0]                                                                    # noqa: E731
    number = lambda p: int(float(first(p)["amount"])) if first(p) and first(p).get("amount") else None         # noqa: E731
    return {"team": (row["datavalue"] or {}).get("id"), "from": day(first("P580")), "to": day(first("P582")), "games": number("P1350"), "goals": number("P1351")}


def in_squad(s: dict, year: int) -> bool | None:
    """At the club for the final in May of that year? None when only the years are known and one of them is this one."""
    if not s["from"] or s["from"][:4] > str(year) or (s["to"] and s["to"][:4] < str(year)):
        return False if s["from"] else None
    start = True if s["from"][:4] < str(year) else None if len(s["from"]) == 4 else s["from"][5:] <= "02"
    end = True if not s["to"] or s["to"][:4] > str(year) else None if len(s["to"]) == 4 else s["to"][5:] >= "05"
    return False if False in (start, end) else None if None in (start, end) else True


def european_cups(stints: list[dict]) -> bool | None:
    seen = []
    for y, club in EUROPE.items():
        there = [in_squad(s, y) for s in stints if s["club"] == club]
        loan = any(s["club"] != club and in_squad(s, y) is not False for s in stints if s["from"])       # two clubs in one spring
        seen += [None if loan and t else t for t in there]
    return True if True in seen else None if None in seen else False


def person(name: str, rows: list[dict], clubs: dict[str, str | None], unknown: set[str]) -> dict:
    of = lambda p: [r["datavalue"] for r in rows if r["property"] == p and r["datavalue"] and r["rank"] != "deprecated"]      # noqa: E731
    teams = [stint(r) for r in rows if r["property"] == "P54" and r["rank"] != "deprecated" and r["datavalue"]]
    unknown |= {t["team"] for t in teams if t["team"] not in clubs and t["team"] not in NATIONS}
    stints = sorted(({"club": clubs[t["team"]], **{k: t[k] for k in ("from", "to", "games", "goals")}} for t in teams if clubs.get(t["team"])), key=lambda s: (s["from"] or "9999", s["to"] or "9999"))
    caps: dict[str, list[int]] = {}
    for t in teams:
        if t["team"] in NATIONS:
            c = caps.setdefault(NATIONS[t["team"]], [0, 0])
            c[0] += t["games"] or 0
            c[1] += t["goals"] or 0
    main = max(caps, key=lambda c: caps[c][0]) if caps else None
    groups = {GROUPS[v["id"]] for v in of("P413") if v.get("id") in GROUPS}
    born = [v["time"][1:11] for v in of("P569") if v.get("time")]
    height = [float(v["amount"]) for v in of("P2048") if v.get("amount")]
    height = [h * 100 if h < 3 else h for h in height]
    return {"name": name, "dob": BORN.get(name) or (max(born).replace("-00", "-01") if born and max(born) > "1850" else None), "group": GROUP.get(name) or (groups.pop() if len(groups) == 1 else None), "country": main or COUNTRY.get(name), "also": sorted(set(caps) - {main}),
            "caps": caps[main][0] or None if main else None, "goals": caps[main][1] if main and caps[main][0] else None, "height": round(height[0]) if height and 150 < height[0] < 215 else None, "stints": stints}


def main() -> int:
    people = list(csv.DictReader(LIST.open(encoding="utf-8")))
    clubs = read_json(CLUBS) or {}
    if "--cached" in sys.argv:
        import pyarrow.parquet as pq
        rows = pq.read_table(sys.argv[sys.argv.index("--cached") + 1]).to_pylist()
    else:
        rows = fetch({p["wikidata_id"] for p in people})
    by: dict[str, list[dict]] = {}
    for r in rows:
        by.setdefault(r["id"], []).append(r)
    cups: dict[str, int] = {}
    for names in WORLD_CUP.values():
        for n in names.split(", "):
            cups[n] = cups.get(n, 0) + 1
    sure = {n: v for v, names in FINALS.items() for n in names.split(", ")}
    unknown: set[str] = set()
    out = {}
    for p in people:
        q = person(p["name"], by.get(p["wikidata_id"], []), clubs, unknown)
        if not q["dob"] or not q["stints"]:
            print(f"Left out, no career found: {p['name']} ({p['wikidata_id']})")
            continue
        homonym = q["name"] == "Luis Suárez" and q["dob"] > "1980"                        # the other one won the 1960 Ballon d'Or
        won = {"World Cup": q["name"] in cups, "Champions League": sure.get(q["name"], european_cups(q["stints"])), "Ballon d'Or": q["name"] in BALLON_DOR and not homonym}
        out[p["wikidata_id"]] = {**q, "won": sorted(k for k, v in won.items() if v), "unsure": sorted(k for k, v in won.items() if v is None),
                                 "star": p["star"] == "1", "fotmob_id": int(p["fotmob_id"]) if p["fotmob_id"] else None}
    missing = [n for n in {*cups, *BALLON_DOR} if n not in {p["name"] for p in people}]
    print(f"{len(out)} careers, {sum(p['star'] for p in out.values())} household names, {sum(p['fotmob_id'] is not None for p in out.values())} still in our own data")
    print("Winners not in the list:", ", ".join(sorted(missing)) or "none")
    if unknown:
        print(f"{len(unknown)} teams without a name in {CLUBS.name}:", " ".join(sorted(map(str, unknown))))
    write_gz(LEGENDS, out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
