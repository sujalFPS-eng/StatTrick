"""Sign in with Google, as a second way into the accounts of api/accounts.py.

The browser goes to Google and comes back to /play/google with a one-time code. This module swaps the code for
Google's answer, server to server, and keeps one thing of it: a scrambled form of the number Google has for that
person. No email, no real name. A new person then picks the player name their friends will see.

Needs GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET; without them the site shows no Google button. The site's address
followed by /play/google must be an "Authorized redirect URI" of that client in Google's console.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import time

import requests
from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError

from api import accounts, guard
from api.accounts import Refused

log = logging.getLogger("stattrick.api")
TOKEN_URL = "https://oauth2.googleapis.com/token"
BACK = "/play/google"                                      # the page Google sends people back to (web/src/pages/Google.tsx)
TICKET_SECONDS = 1200                                      # how long a new person has to pick a name
FOR_ALL = 600                                              # sign-ins in five minutes, all visitors together
_all: dict[str, list[float]] = {}


def client_id() -> str | None:
    known = os.getenv("GOOGLE_CLIENT_ID", "").strip(), os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
    return known[0] if all(known) else None


def _secret() -> str:
    return os.getenv("GOOGLE_CLIENT_SECRET", "").strip()


def _claims(token: str) -> dict:
    """What an ID token says. It came straight from Google over HTTPS, so its signature needs no check
    (developers.google.com/identity/openid-connect/openid-connect)."""
    part = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))


def person(code: str, verifier: str, nonce: str, site: str, visitor: str) -> str:
    """Who came back from Google, as the key we keep for them."""
    if not client_id():
        raise Refused("Signing in with Google isn't available right now.", 503)
    accounts._slow_down(f"google {visitor}", 20)
    if guard.too_many(_all, "all", FOR_ALL, 300):
        raise Refused("We're very busy right now. Try again in a few minutes.", 503)
    try:
        r = requests.post(TOKEN_URL, timeout=10, data={"grant_type": "authorization_code", "code": code, "code_verifier": verifier,
                                                       "client_id": client_id(), "client_secret": _secret(), "redirect_uri": site + BACK})
        said = r.json()
    except (requests.RequestException, ValueError):
        raise Refused("We can't reach Google right now. Try again in a minute.", 503) from None
    if r.status_code != 200:
        if said.get("error") != "invalid_grant":                 # not an old or used code, so our own settings are wrong
            log.error("Google sign-in refused: %s", said.get("error"))
        raise Refused("Google didn't accept that sign-in. Try again.", 401)
    try:
        c = _claims(said["id_token"])
        ok = c["iss"] in ("https://accounts.google.com", "accounts.google.com") and c["aud"] == client_id() and c["exp"] > time.time() and hmac.compare_digest(c["nonce"], nonce)
        sub = str(c["sub"])
    except (KeyError, IndexError, ValueError, TypeError):
        ok, sub = False, ""
    if not ok or not sub:
        raise Refused("Google didn't accept that sign-in. Try again.", 401)
    return hashlib.sha256(f"google {sub}".encode()).hexdigest()


# ---------------------------------------------------------------------------- new people pick a name first
def _sign(text: str) -> str:
    return hmac.new(f"ticket {_secret()}".encode(), text.encode(), hashlib.sha256).hexdigest()


def ticket(key: str) -> str:
    text = f"{key}.{int(time.time()) + TICKET_SECONDS}"
    return f"{text}.{_sign(text)}"


def _open_ticket(t: str) -> str:
    text, _, sign = t.rpartition(".")
    key, _, until = text.partition(".")
    if not client_id() or not hmac.compare_digest(sign.encode(), _sign(text).encode()) or int(until) < time.time():
        raise Refused("That took too long. Sign in with Google again.", 401)
    return key


def _owner(c, key: str):
    return c.execute(select(accounts.users).join(accounts.google, accounts.google.c.user_id == accounts.users.c.id).where(accounts.google.c.person == key)).first()


def sign_in(code: str, verifier: str, nonce: str, site: str, visitor: str) -> dict:
    """The account that goes with this Google login, or a ticket to make one."""
    key = person(code, verifier, nonce, site, visitor)
    with accounts._begin() as c:
        u = _owner(c, key)
        return {"token": accounts._open_session(c, u.id), "name": u.name, "code": u.code} if u else {"ticket": ticket(key)}


def sign_up(name: str, given: str, visitor: str) -> dict:
    key = _open_ticket(given)
    if not accounts.NAME.match(name):
        raise Refused("A name is 3 to 20 letters, numbers or underscores.")
    with accounts._begin() as c:
        if u := _owner(c, key):                                  # sent twice, or finished in another tab
            return {"token": accounts._open_session(c, u.id), "name": u.name, "code": u.code}
    accounts._slow_down(f"new {visitor}", 10)
    return accounts._create(name, "", key)


def connect(token: str | None, code: str, verifier: str, nonce: str, site: str, visitor: str) -> dict:
    """Lets the account that is logged in be opened with Google too."""
    with accounts._begin() as c:
        accounts._me(c, token)
    key = person(code, verifier, nonce, site, visitor)
    taken = Refused("That Google account already belongs to another player.", 409)
    try:
        with accounts._begin() as c:
            me, u = accounts._me(c, token), _owner(c, key)
            if u and u.id != me.id:
                raise taken
            if c.execute(select(accounts.google.c.person).where(accounts.google.c.user_id == me.id, accounts.google.c.person != key)).first():
                raise Refused("Your account already goes with a different Google account.", 409)
            if not u:
                c.execute(insert(accounts.google).values(person=key, user_id=me.id))
            return {"name": me.name}
    except IntegrityError:
        raise taken from None
