"""The public leaderboard of the solo games: worldwide and by country.

Nobody is on it without knowing: a new player is told and asked while signing up, and accounts from before that have to
join, because they were promised that only friends see their name. The country is up to them; "" = the world board only.

The browser reports the results and the answers are in a public repository, so a made-up result can't be told from a
real one. What keeps the board fair enough: a result is worth at most 100 points, each daily puzzle counts once, and
only when it reaches us on its day or the day after (accounts.sync). So nobody can send in a year of perfect days.
Nor start ahead: a day shows once it has begun for whoever looks, and an account can't show more days than it has
existed, counting the first. What is held back isn't lost, it shows when its time comes.
To take someone off for good, set `banned` for them in game_board_members.
"""
from __future__ import annotations

import re
import threading
import time
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import extract, func, insert, or_, select, update

from api import accounts, game
from api.accounts import Refused, members, points, users

TOP = 50
KEEP = 60                    # seconds a visitor without an account may see an older board; saves waking the database
# ISO codes, with the four home nations in place of GB. web/src/lib/countries.ts has the same list
COUNTRIES = frozenset("""
AD AE AF AG AI AL AM AO AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV
CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ENG ER ES ET FI FJ FK FM FO FR GA GD GE GF GG GH GI GL GM GN GP GQ GR GT GU GW GY HK HN HR HT HU ID IE IL
IM IN IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU
MV MW MX MY MZ NA NC NE NF NG NI NIR NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SCO SD SE SG SH SI SJ
SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG US UY UZ VA VC VE VG VI VN VU WAL WF WS XK YE YT ZA ZM ZW
""".split())

# Names strangers shouldn't have to read. PARTS are refused anywhere in a name, WORDS only on their own (or with an ENDING),
# so that Arsenal_fan, Dickson and Cockburn are fine. It catches the obvious; the rest is what `banned` is for.
PARTS = ("nigger", "nigga", "faggot", "fuck", "fcuk", "cunt", "wanker", "bitch", "dickhead", "hitler", "rapist", "whore", "wetback", "kkk", "pedophile", "paedo", "blowjob", "asshole", "bullshit",
         "stattrick")                                  # nobody speaks for us
WORDS = {"shit", "shitty", "slut", "twat", "dick", "cock", "pussy", "penis", "vagina", "porn", "rape", "nazi", "fag", "retard", "spic", "kike",
         "paki", "chink", "gook", "coon", "tranny", "arse", "arsehole", "bastard", "cum", "jizz", "tits", "isis", "admin", "moderator"}
ENDINGS = ("", "s", "es", "head", "heads", "face")
FINE = ("scunthorpe",)
_LOOKS = [str.maketrans(a, b) for a, b in (("", ""), ("013457", "oieast"), ("013457v", "oleastu"), ("013457v", "oieastu"))]

_kept: dict[tuple, tuple[float, dict]] = {}
_lock = threading.Lock()


def showable(name: str) -> bool:
    split = re.sub(r"([a-z])([A-Z])", r"\1_\2", name)                       # BigDick -> Big_Dick
    for looks in _LOOKS:
        for text in (name, split):
            text = re.sub(r"([a-z])\1{2,}", r"\1", text.lower().translate(looks))         # shiiit
            for fine in FINE:
                text = text.replace(fine, "_")
            words = [w for w in re.split(r"[_\d]+", text) if w]
            spelled = re.findall(r"(?<![a-z])[a-z](?:[_\d]+[a-z](?![a-z]))+", text)          # s_h_i_t
            words += [re.sub(r"[_\d]", "", w) for w in (*spelled, text)]
            if any(p in words[-1] for p in PARTS) or any(w.removesuffix(e) in WORDS for w in words for e in ENDINGS):
                return False
    return True


def forget() -> None:
    """Someone joined, moved or left: nobody should see the old board."""
    with _lock:
        _kept.clear()


def join(token: str | None, country: str) -> dict:
    """On the board for this country, or moved to it."""
    if country and country not in COUNTRIES:
        raise Refused("Pick a country from the list.")
    with accounts._begin() as c:
        me = accounts._me(c, token)
        accounts._slow_down(f"board {me.id}", 20)
        if not showable(me.name):
            raise Refused("We can't show your player name to everyone. Your points and friends are not affected.")
        c.execute(select(users.c.id).where(users.c.id == me.id).with_for_update())            # two taps at once: one after the other
        was = c.execute(select(members).where(members.c.user_id == me.id)).first()
        if was is None:
            c.execute(insert(members).values(user_id=me.id, country=country, shown=True, banned=False))
        elif was.banned:
            raise Refused("This account can't join the leaderboard.", 403)
        else:
            c.execute(update(members).where(members.c.user_id == me.id).values(country=country, shown=True))
    forget()
    return {"country": country}


def leave(token: str | None) -> None:
    """Off the board. The row stays, so that leaving doesn't lift a ban."""
    with accounts._begin() as c:
        me = accounts._me(c, token)
        c.execute(update(members).where(members.c.user_id == me.id).values(shown=False))
    forget()


def table(token: str | None, today: str, period: str, country: str | None) -> dict:
    """The best TOP of this week (Monday to Sunday) or of all time; equal points share a place.
    players: how many have points. me: where I am, None for a guest or someone who hasn't joined."""
    if country is not None and country not in COUNTRIES:
        raise Refused("Pick a country from the list.")
    now = datetime.now(timezone.utc)
    day = min(max(today, (now - timedelta(hours=12)).date().isoformat()), game.last_day())           # it can only be today somewhere
    key = (day, period, country)
    if token is None:
        with _lock:
            at, kept = _kept.get(key, (0.0, None))
        if kept and time.time() - at < KEEP:
            return kept

    nth = func.dense_rank().over(partition_by=points.c.user_id, order_by=points.c.day.desc())          # 1 = their latest day
    begun = select(points, nth.label("nth")).where(points.c.day <= day).subquery()
    age = int(now.timestamp()) - extract("epoch", users.c.created_at)
    total = func.sum(begun.c.points)
    q = (select(begun.c.user_id, users.c.name, members.c.country, total.label("points"),
                func.rank().over(order_by=total.desc()).label("place"), func.count().over().label("players"))
         .join(users, users.c.id == begun.c.user_id).join(members, members.c.user_id == begun.c.user_id)
         .where(or_(begun.c.nth == 1, (begun.c.nth - 1) * 86400 <= age), members.c.shown.is_(True), members.c.banned.is_(False)).group_by(begun.c.user_id, users.c.name, members.c.country).having(total > 0))
    if country:
        q = q.where(members.c.country == country)
    if period == "week":
        d = date.fromisoformat(day)
        monday = d - timedelta(days=d.weekday())
        q = q.where(begun.c.day.between(monday.isoformat(), (monday + timedelta(days=6)).isoformat()))
    ranked = q.subquery()
    row = lambda r, mine: {"place": r.place, "name": r.name, "country": r.country, "points": int(r.points), "me": r.user_id == mine}      # noqa: E731
    with accounts._begin() as c:
        me = accounts._me(c, token) if token is not None else None
        mine = me.id if me else None
        rows = c.execute(select(ranked).order_by(ranked.c.place, func.lower(ranked.c.name)).limit(TOP)).all()
        joined = c.execute(select(members.c.country).where(members.c.user_id == mine, members.c.shown.is_(True), members.c.banned.is_(False))).first() if me else None
        own = next((r for r in rows if r.user_id == mine), None) or (c.execute(select(ranked).where(ranked.c.user_id == mine)).first() if joined else None)
    out = {"rows": [row(r, mine) for r in rows], "players": rows[0].players if rows else 0,
           "me": {"country": joined.country, "place": own and own.place, "points": int(own.points) if own else 0} if joined else None}
    if token is None:
        with _lock:
            _kept[key] = (time.time(), out)
            for k in [k for k, (at, _) in _kept.items() if time.time() - at > KEEP]:
                del _kept[k]
    return out
