"""Who can appear in the games, and what is known about them: today's players and legends in one shape.

Today's players come from FotMob (src/build_game.py), legends and the early clubs of veterans from Wikidata
(src/build_legends.py). fits() is the one place that decides whether a player belongs in a group.
"""
from __future__ import annotations

TROPHIES = ["Champions League", "World Cup", "Ballon d'Or", "Premier League", "LaLiga", "Serie A", "Bundesliga", "Ligue 1", "Europa League", "EURO", "Copa América", "FA Cup"]
EVERYONE = TROPHIES[:3]            # known for legends too
GROUP_NAMES = {"GK": "Goalkeeper", "DEF": "Defender", "MID": "Midfielder", "FWD": "Forward"}
CAPS_STALE = 12                    # caps are from June 2026: this close to a limit we can't be sure
TODAY_BALLON = {"Lionel Messi", "Cristiano Ronaldo", "Luka Modrić", "Karim Benzema", "Rodri", "Ousmane Dembélé", "Harry Kane"}     # add October's winner


def person(p: dict, early: dict | None = None) -> dict:
    """One of today's players. early: their Wikidata career."""
    doubt = set((early or {}).get("unsure", []))         # one rule for every game: a title the legends' list can't settle is "not sure"
    won = None if p["trophies"] is None else {t for t, _ in p["trophies"]} - doubt
    ballon = ["Ballon d'Or"] if p["name"] in TODAY_BALLON else []
    return {"name": p["name"], "dob": p["dob"], "group": p["group"], "country": p["country"], "also": (early or {}).get("also", []), "height": p["height"], "caps": p["caps"], "shirt": p["shirt"],
            "goals": p["goals"], "club": p["club"], "clubs": sorted({s["club"] for s in p["stints"]} | {s["club"] for s in (early or {}).get("stints", [])} | set(p.get("early") or [])),
            "won": [t for t in TROPHIES if t in (won or ())] + ballon, "unsure": [t for t in TROPHIES if t != "Ballon d'Or" and (won is None or t in doubt)], "legend": False, "star": False}


def legend(p: dict) -> dict:
    return {**{k: p[k] for k in ("name", "dob", "group", "country", "also", "height", "caps", "goals", "star")}, "shirt": None, "club": None, "clubs": sorted({s["club"] for s in p["stints"]}),
            "won": p["won"], "unsure": p["unsure"] + [t for t in TROPHIES if t not in EVERYONE], "legend": True}


def everyone(players: dict[int, dict], legends: dict[str, dict]) -> dict[int, dict]:
    """By id: FotMob's number, or the Wikidata number with a minus for a legend."""
    early = {p["fotmob_id"]: p for p in legends.values() if p["fotmob_id"]}
    out = {i: person(p, early.get(i)) for i, p in players.items()}
    out.update({-int(q[1:]): legend(p) for q, p in legends.items() if p["fotmob_id"] not in players})
    return out


def fits(p: dict, kind: str, value) -> bool | None:
    """Does the player belong in this group? None = we can't be sure."""
    if kind == "club":
        return value in p["clubs"]
    if kind == "country":
        return True if p["country"] == value else None if p["country"] is None or value in p["also"] else False
    if kind == "trophy":
        return True if value in p["won"] else None if value in p["unsure"] else False
    if kind == "born":
        return int(p["dob"][:4]) <= value
    if kind == "shirt":
        return None if p["shirt"] is None else p["shirt"] == value
    if kind == "position":
        return None if p["group"] is None else p["group"] == value
    if kind == "caps":
        stale = 0 if p["legend"] else CAPS_STALE
        return None if p["caps"] is None or value - stale <= p["caps"] < value else p["caps"] >= value
    if kind == "tall":
        return None if p["height"] is None else p["height"] >= value
    raise ValueError(kind)


def label(kind: str, value) -> str:
    return {"club": f"Played for {value}", "country": f"From {NATION.get(value, value)}", "trophy": f"Won {value}" if value in ("LaLiga", "Serie A", "Ligue 1") else f"Won the {value}", "shirt": f"Wear number {value}",
            "caps": f"{value} or more games for their country", "tall": f"At least {value} cm tall", "born": f"Born in {value} or earlier",
            "position": GROUP_NAMES.get(value, "")}[kind]


NATION = {"Netherlands": "the Netherlands", "United States": "the United States", "Czech Republic": "the Czech Republic", "Cote d'Ivoire": "Ivory Coast", "Korea, South": "South Korea",
          "Bosnia-Herzegovina": "Bosnia and Herzegovina"}
