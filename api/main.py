"""StatTrick API (FastAPI). Run locally with:

    DATABASE_URL=postgresql+psycopg://... uvicorn api.main:app --reload

On Render the same command runs from render.yaml. ALLOWED_ORIGINS is a comma-separated list
of front-end origins allowed to call the API from a browser (defaults to the Vite dev server).
"""
from __future__ import annotations

import logging
import os
import threading
import time
import urllib.request
from contextlib import asynccontextmanager
from datetime import date
from typing import Annotated, Literal

from api import live_data

live_data.activate()       # before src.common is imported: data files come from data/.live

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402
from fastapi.exceptions import RequestValidationError  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.middleware.gzip import GZipMiddleware  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402
from sqlalchemy.exc import SQLAlchemyError  # noqa: E402
from starlette.concurrency import run_in_threadpool  # noqa: E402

from api import accounts, board, counts, daily, game, google, guard, matches, news, services, stories, studio  # noqa: E402
from api.store import DataStore, NotReady, get_store, warm  # noqa: E402

log = logging.getLogger("stattrick.api")


def _preload(again: float = 60):
    while True:
        try:
            live_data.settle(lambda: warm(get_store()))
            log.info("Data loaded")
            return
        except Exception:                  # the first request will retry and report the error
            log.exception("Preloading data failed")
        if live_data.fit():
            return
        time.sleep(again)                  # a new version that isn't let in gets no requests, so it has to retry by itself


STAY_AWAKE = 10 * 60          # Render's free plan stops a service after 15 minutes without a request


def _stay_awake(url: str, stop: threading.Event):
    """Visit our own public address before Render would stop us. If we are stopped anyway, web/api/keep-awake.js
    (Vercel, every 15 minutes) and .github/workflows/keep_api_awake.yml start us again."""
    while not stop.wait(STAY_AWAKE):
        try:
            urllib.request.urlopen(f"{url}/health", timeout=60).close()
        except Exception as e:                                            # noqa: BLE001
            log.warning("Keep-awake visit failed: %s", e)


@asynccontextmanager
async def lifespan(_app):
    # Load Neon in the background at boot, so the first visitor after a restart doesn't wait for it.
    if os.getenv("STATTRICK_PRELOAD", "1") != "0":
        live_data.on_trial()
        threading.Thread(target=_preload, daemon=True).start()
    stop = threading.Event()
    if url := os.getenv("RENDER_EXTERNAL_URL"):       # set by Render
        threading.Thread(target=_stay_awake, args=(url.rstrip("/"), stop), daemon=True).start()
    threading.Thread(target=counts.keep_saving, args=(stop,), daemon=True).start()
    yield
    stop.set()
    await run_in_threadpool(counts.save)


app = FastAPI(title="StatTrick API", version="0.1.0", lifespan=lifespan,
              description="Valuation, clones, system fit and scouting tools behind StatTrick.")

origins = [o.strip().rstrip("/") for o in os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",") if o.strip()]
app.add_middleware(guard.Guard)
app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"], allow_headers=["*"])      # last = outermost, so refusals can be read by the site too


@app.exception_handler(RequestValidationError)
async def invalid(_request, e: RequestValidationError):
    """FastAPI's answer without its copy of what was sent, which could be a password or a megabyte long."""
    return JSONResponse({"detail": [{k: d[k] for k in ("type", "loc", "msg")} for d in e.errors()[:20]]}, status_code=422)


@app.exception_handler(NotReady)
async def not_ready(_request, _e):
    return JSONResponse({"detail": "The player data isn't loaded yet"}, status_code=503)


# Vercel keeps a copy of each answer (web/vercel.json sends /data/* here). For ten minutes it is served as it is; for a
# day after that it is still served at once while Vercel fetches a new one, so a slow or restarting API isn't noticed.
NEVER_SHARED = ("/game", "/count", "/health", "/docs", "/redoc", "/openapi.json")


@app.middleware("http")
async def let_copies_be_kept(request: Request, call_next):
    response = await call_next(request)
    if request.method == "GET" and response.status_code == 200 and "x-curler-token" not in request.headers and not request.url.path.startswith(NEVER_SHARED):
        response.headers["Cache-Control"] = "public, max-age=60"
        response.headers["CDN-Cache-Control"] = "public, max-age=600, stale-while-revalidate=86400"
    return response


Store = Annotated[DataStore, Depends(get_store)]


def _guard(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except services.NotFound as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@app.get("/health")
async def health():
    """Cheap liveness check for Render and the keep-awake pings: never touches the database, and being async it
    answers even while every worker thread is waiting for the data to load. A new version says 503 until it has loaded
    the data once, and Render keeps the old one running until then (live_data.settle)."""
    if not live_data.fit():
        return JSONResponse({"status": "loading"}, status_code=503)
    return {"status": "ok"}


@app.get("/meta")
def meta(store: Store):
    return services.meta(store)


@app.get("/names")
def names(store: Store):
    """Every player and club, for the site map the web build writes (web/seo.ts)."""
    return {"players": sorted(store.players["player"].dropna().unique()), "clubs": store.clubs}


@app.get("/players")
def players(store: Store, q: Annotated[str, Query(max_length=100)] = "", limit: Annotated[int, Query(ge=1, le=200)] = 20, active_only: bool = False):
    return services.search_players(store, q, limit, active_only)


@app.get("/players/{player}")
def player(store: Store, player: str):
    return _guard(services.player_detail, store, player)


@app.get("/players/{player}/clones")
def player_clones(store: Store, player: str, top_k: Annotated[int, Query(ge=1, le=25)] = 5,
                  same_position: bool = False, active_only: bool = True):
    return _guard(services.clones, store, player, top_k, same_position, active_only)


@app.get("/players/{player}/fit")
def player_fit(store: Store, player: str, club: str):
    return _guard(services.fit, store, player, club)


@app.get("/players/{player}/form")
def player_form(store: Store, player: str):
    return _guard(services.form, store, player)


@app.get("/players/{player}/value-history")
def player_value_history(store: Store, player: str):
    return _guard(services.value_history, store, player)


@app.get("/screener")
def screener(store: Store, rank_by: str = "edge_z", max_age: float = 24, min_score: float | None = None,
             min_minutes: float = 1500, position: Annotated[list[str] | None, Query()] = None,
             league: Annotated[list[str] | None, Query()] = None, max_value: float | None = None,
             min_contract: float = 0.0, only_outside_band: bool = True, only_exact: bool = True,
             only_rising: bool = False, active_only: bool = True, limit: Annotated[int, Query(ge=1, le=500)] = 100,
             stayed: bool = True):
    return services.screener(store, rank_by, max_age, min_score, min_minutes, position, league, max_value,
                             min_contract, only_outside_band, only_exact, only_rising, active_only, limit, stayed)


@app.get("/replace")
def replace(store: Store, player: str, club: str | None = None, max_value: Annotated[float | None, Query(allow_inf_nan=False)] = None,
            max_age: float = 28, same_position: bool = True, rank_by: str = "blend", active_only: bool = True):
    return _guard(services.replace, store, player, club, max_value, max_age, same_position, rank_by, active_only)


@app.get("/compare")
def compare(store: Store, player: Annotated[list[str], Query(min_length=1, max_length=4)]):
    return _guard(services.compare, store, player)


@app.get("/clubs/{club}/gaps")
def club_gaps(store: Store, club: str, unit: str | None = None, max_age: float = 28,
              only_below_band: bool = False, active_only: bool = True):
    return _guard(services.gaps, store, club, unit, max_age, only_below_band, active_only)


@app.get("/clubs/{club}")
def club(store: Store, club: str, active_only: bool = True):
    return _guard(services.team, store, club, active_only)


@app.get("/ballon-dor")
def ballon_dor(store: Store, limit: Annotated[int, Query(ge=1, le=100)] = 30):
    return services.ballon_dor(store, limit)


# -- Chart Studio -----------------------------------------------------------------------------------
class StudioRequest(BaseModel):
    text: str = Field(min_length=2, max_length=500)


_studio_calls: dict[str, list[float]] = {}
STUDIO_LIMIT = int(os.getenv("STUDIO_RATE_PER_MIN", "10"))


def _visitor(request: Request) -> str:
    return guard.visitor(request.headers, request.client.host if request.client else None)


@app.post("/studio/parse")
def studio_parse(store: Store, body: StudioRequest, request: Request):
    if guard.too_many(_studio_calls, _visitor(request), STUDIO_LIMIT, 60):
        raise HTTPException(status_code=429, detail="Too many requests; try again in a minute")
    return studio.parse(store, body.text)


@app.get("/studio/data")
def studio_data(store: Store, player: Annotated[list[str] | None, Query(max_length=4)] = None,
                stat: Annotated[list[str] | None, Query(max_length=studio.MAX_STATS)] = None, chart: str = "bar",
                basis: str = "per90", limit: Annotated[int, Query(ge=3, le=25)] = 10, position: Annotated[list[str] | None, Query()] = None,
                league: str | None = None, club: str | None = None, under_age: float | None = None,
                season: Annotated[str | None, Query(pattern=r"^20\d\d-20\d\d$")] = None, competition: Literal["ucl"] | None = None,
                country: str | None = None, born_from: int | None = None, born_to: int | None = None, over_age: float | None = None,
                max_value: float | None = None, min_value: float | None = None, order: Literal["asc", "desc"] = "desc",
                contract: Annotated[int | None, Query(ge=2020, le=2050)] = None, side: Literal["Left", "Right"] | None = None):
    if chart == "top":
        return studio.top(store, (stat or [""])[0], basis, limit, position or [], league, club, under_age, season, competition, country,
                          born_from, born_to, over_age, max_value, min_value, order, contract, side)
    if chart == "scatter" and not player:
        return studio.field(store, stat or [], position, league, club)
    return studio.data(store, player or [], stat or [], chart)


@app.get("/stories")
def story_ideas(store: Store):
    return stories.stories(store)


# -- Curler, the daily game ---------------------------------------------------------------------------
# No Store here: the game reads its own files, so it keeps working while the database is waking up.
class GameTurn(BaseModel):
    date: str = Field(pattern=game.KEY)
    turn: int = Field(ge=1, le=game.TURNS)
    guess: int | None = None


@app.get("/game/players")
def game_players():
    return game.guessable()


@app.get("/game/puzzle")
def game_puzzle(date: Annotated[str, Query(pattern=game.KEY)]):
    return _guard(game.puzzle, date)


@app.get("/game/calendar")
def game_calendar():
    return game.calendar()


@app.post("/game/turn")
def game_turn(body: GameTurn):
    return _guard(game.turn, body.date, body.turn, body.guess)


# -- The other daily games -----------------------------------------------------------------------------
@app.get("/game/daily/calendar")
def daily_calendar():
    return daily.calendar()


@app.get("/game/daily/deck")
def daily_deck():
    return daily.deck()


@app.get("/game/daily/sheet/check")
def sheet_check(date: Annotated[str, Query(pattern=daily.DAY)], square: Annotated[int, Query(ge=0, le=8)], guess: int):
    return _guard(daily.check, date, square, guess)


@app.get("/game/daily/sheet/solutions")
def sheet_solutions(date: Annotated[str, Query(pattern=daily.DAY)]):
    return _guard(daily.solutions, date)


@app.get("/game/daily/{which}")
def daily_puzzle(which: Literal["duel", "four", "sheet"], date: Annotated[str, Query(pattern=daily.DAY)]):
    return _guard(daily.puzzle, which, date)


# -- Accounts and friends (guests never call these) -----------------------------------------------
Token = Annotated[str | None, Header(alias="X-Curler-Token", max_length=100)]
Password = Annotated[str, Field(max_length=200)]


class OnBoard(BaseModel):
    board: bool = False          # the box "Show me on the world leaderboard"


class Login(BaseModel):
    name: str = Field(max_length=40)
    password: Password


class SignUp(Login, OnBoard):
    pass


class GameResult(BaseModel):
    marks: str = Field(pattern=accounts.MARKS.pattern)
    daily: bool


class PlayResult(BaseModel):
    marks: str = Field(pattern=daily.MARKS)
    daily: bool


class Results(BaseModel):
    results: dict[Annotated[str, Field(pattern=game.KEY)], GameResult] = Field(max_length=5000)
    plays: dict[Annotated[str, Field(pattern=daily.KEY)], PlayResult] = Field(default={}, max_length=5000)
    best: int = Field(default=0, ge=0, le=5000)


class FriendCode(BaseModel):
    code: str = Field(max_length=40)


class FriendName(BaseModel):
    name: str = Field(max_length=40)


class Closing(BaseModel):
    password: Password


def _account(fn, *args):
    try:
        return fn(*args) or {"ok": True}
    except accounts.Refused as e:
        raise HTTPException(status_code=e.status, detail=str(e)) from e
    except SQLAlchemyError as e:
        log.exception("Game accounts: database error")
        raise HTTPException(status_code=503, detail="We can't reach accounts right now. Your game is saved on this device.") from e


def _on_board(account: dict, body: OnBoard) -> dict:
    """A new account, on the leaderboard if they want. A name that can't be shown to everyone is no reason to fail."""
    if body.board:
        try:
            _account(board.join, account["token"], "")
        except HTTPException:
            pass
    return account


@app.post("/game/signup")
def game_signup(body: SignUp, request: Request):
    return _on_board(_account(accounts.sign_up, body.name.strip(), body.password, _visitor(request)), body)


@app.post("/game/login")
def game_login(body: Login, request: Request):
    return _account(accounts.log_in, body.name.strip(), body.password, _visitor(request))


class FromGoogle(BaseModel):
    code: str = Field(max_length=2000)
    verifier: str = Field(min_length=43, max_length=128)
    nonce: str = Field(min_length=16, max_length=128)


class NewPlayer(OnBoard):
    ticket: str = Field(max_length=300)
    name: str = Field(max_length=40)


def _site(request: Request) -> str:
    """The page that asks. Google wants to hear the address it sent the person back to."""
    at = request.headers.get("origin", "")
    if at not in origins:
        raise HTTPException(status_code=403, detail="Signing in with Google only works on our own site.")
    return at


@app.get("/game/google")
def game_google():
    """The public half of our Google settings; None = the site shows no Google button."""
    return {"client_id": google.client_id()}


@app.post("/game/google")
def game_google_sign_in(body: FromGoogle, request: Request):
    return _account(google.sign_in, body.code, body.verifier, body.nonce, _site(request), _visitor(request))


@app.post("/game/google/name")
def game_google_sign_up(body: NewPlayer, request: Request):
    return _on_board(_account(google.sign_up, body.name.strip(), body.ticket, _visitor(request)), body)


@app.post("/game/google/connect")
def game_google_connect(body: FromGoogle, request: Request, token: Token = None):
    return _account(google.connect, token, body.code, body.verifier, body.nonce, _site(request), _visitor(request))


@app.post("/game/logout")
def game_logout(token: Token = None):
    return _account(accounts.log_out, token)


# A second copy of the login, in a cookie. Safari throws away what a page saves itself (web/src/lib/account.ts) after a week
# without a visit, or sooner, but not a cookie that the server set. The site reaches these two through its own address
# (/session in web/vercel.json), so the cookie belongs to the site; scripts can't read it and it goes to no other path.
COOKIE = {"key": "curler", "path": "/session", "secure": True, "httponly": True, "samesite": "strict"}


@app.get("/game/session")
def game_session(request: Request, response: Response, token: Token = None):
    """The login this browser holds, from the page (which renews the cookie) or else from the cookie. None = a guest."""
    if not (token := token or request.cookies.get("curler")):
        return {"account": None}
    try:
        account = _account(accounts.keep_session, token)
    except HTTPException as e:
        if e.status_code != 401:
            raise
        response.delete_cookie(**COOKIE)
        return {"account": None}
    response.set_cookie(value=token, max_age=accounts.SESSION_DAYS * 86400, **COOKIE)
    return {"account": account}


@app.post("/game/session/end")
def game_session_end(request: Request, response: Response):
    if token := request.cookies.get("curler"):
        _account(accounts.log_out, token)
    response.delete_cookie(**COOKIE)
    return {"ok": True}


@app.post("/game/close-account")
async def game_close(body: Closing, token: Token = None):
    matches.forget((await run_in_threadpool(_account, accounts.close_account, token, body.password)))
    board.forget()
    return {"ok": True}


@app.post("/game/results")
def game_results(body: Results, token: Token = None):
    return _account(accounts.sync, token, {k: r.model_dump() for k, r in body.results.items()}, {k: r.model_dump() for k, r in body.plays.items()}, body.best)


@app.get("/game/friends")
def game_friends(today: Annotated[date, Query(ge=date(2026, 1, 1), le=date(2100, 1, 1))], token: Token = None, invite: Annotated[str | None, Query(max_length=40)] = None):
    return _account(accounts.table, token, today.isoformat(), invite)


@app.post("/game/friends")
def game_add_friend(body: FriendCode, token: Token = None):
    return _account(accounts.add_friend, token, body.code)


@app.post("/game/friends/remove")
def game_remove_friend(body: FriendName, token: Token = None):
    return _account(accounts.remove_friend, token, body.name)


@app.post("/game/friends/code")
def game_new_code(token: Token = None):
    return _account(accounts.new_code, token)


class Country(BaseModel):
    country: str = Field(max_length=3)


@app.get("/game/board")
def game_board(today: Annotated[date, Query(ge=date(2026, 1, 1), le=date(2100, 1, 1))], period: Literal["week", "all"] = "week",
               country: Annotated[str | None, Query(max_length=3)] = None, token: Token = None):
    return _account(board.table, token, today.isoformat(), period, country)


@app.post("/game/board/join")
def game_board_join(body: Country, token: Token = None):
    return _account(board.join, token, body.country)


@app.post("/game/board/leave")
def game_board_leave(token: Token = None):
    return _account(board.leave, token)


# -- 1v1 matches --------------------------------------------------------------------------------------
# All POST, with the match in the body: a browser asks permission once per address, and there are only a few this way.
MatchId = Annotated[str, Field(pattern=r"^[A-Za-z0-9]{8}$")]
MatchKey = Annotated[str, Field(min_length=10, max_length=60)]


class NewMatch(BaseModel):
    game: Literal["curler", "duel", "four", "sheet"]
    name: str | None = Field(default=None, max_length=40)
    friend: str | None = Field(default=None, max_length=40)
    rounds: int | None = None          # Curler only: matches.LENGTHS


class JoinMatch(BaseModel):
    id: MatchId
    name: str | None = Field(default=None, max_length=40)
    key: MatchKey | None = None


class SeeMatch(BaseModel):
    id: MatchId
    key: MatchKey | None = None
    after: int = 0
    at: float = 0
    away: bool = False


class MySeat(BaseModel):
    id: MatchId
    key: MatchKey


class MatchMove(MySeat):
    round: int = Field(ge=0, le=20)
    guess: Literal["a", "b", "pass"] | int | Annotated[list[int], Field(max_length=4)]
    square: int | None = Field(default=None, ge=0, le=8)
    t: float = Field(ge=0, le=1000, allow_inf_nan=False)


async def _match(job):
    """JSONResponse: the answers are plain already, and FastAPI's own look through them is slow on a small server."""
    try:
        return JSONResponse(await job)
    except accounts.Refused as e:
        raise HTTPException(status_code=e.status, detail=str(e)) from e
    except SQLAlchemyError as e:
        log.exception("1v1: database error")
        raise HTTPException(status_code=503, detail="We can't reach the matches right now. Try again in a few seconds.") from e


@app.post("/game/match/new")
async def match_new(body: NewMatch, request: Request, token: Token = None):
    return await _match(matches.new(token, body.game, body.name, body.friend, _visitor(request), body.rounds))


@app.post("/game/match/join")
async def match_join(body: JoinMatch, token: Token = None):
    return await _match(matches.join(token, body.id, body.name, body.key))


@app.post("/game/match/state")
async def match_state(body: SeeMatch):
    return await _match(matches.state(body.id, body.key, body.after, body.at, body.away))


@app.post("/game/match/start")
async def match_start(body: MySeat):
    return await _match(matches.start(body.id, body.key))


@app.post("/game/match/move")
async def match_move(body: MatchMove):
    return await _match(matches.move(body.id, body.key, body.round, body.guess, body.square, body.t))


@app.post("/game/match/again")
async def match_again(body: MySeat, request: Request):
    return await _match(matches.again(body.id, body.key, _visitor(request)))


@app.get("/game/matches")
def game_matches(token: Token = None):
    return _account(matches.mine, token)


# -- Counting what is used: totals per day, nothing about anyone ------------------------------------
class Used(BaseModel):
    what: str = Field(max_length=30)


_counted: dict[str, list[float]] = {}


@app.post("/count")
async def count(body: Used, request: Request):
    if body.what in counts.NAMES and not guard.too_many(_counted, _visitor(request), 60, 60):
        counts.add(body.what)
    return {"ok": True}


@app.get("/counts")
def count_totals(key: Annotated[str, Header(alias="X-Numbers-Key", max_length=100)] = ""):
    if not counts.may_see(key):
        raise HTTPException(status_code=404, detail="Not found")
    try:
        return counts.totals()
    except SQLAlchemyError as e:
        raise HTTPException(status_code=503, detail="We can't reach the numbers right now. Try again in a minute.") from e


# -- News -------------------------------------------------------------------------------------------
news_cache = news.NewsCache()


@app.get("/news")
def news_feed(store: Store, transfers_only: bool = True, limit: Annotated[int, Query(ge=1, le=100)] = 40):
    items = news.tag_players(news_cache.general(), store.names)
    if transfers_only:
        items = [i for i in items if news.is_transfer(i)]
    return {"items": items[:limit], "sources": sorted({i["source"] for i in items})}


@app.get("/news/roundup")
def news_roundup(store: Store):
    items = [i for i in news.tag_players(news_cache.general(), store.names) if news.is_transfer(i)]
    return news_cache.roundup(items)


@app.get("/players/{player}/news")
def player_news(store: Store, player: str, limit: Annotated[int, Query(ge=1, le=50)] = 15):
    row = _guard(services._require, store, player)
    club = row.get("squad")
    tl = store.timeline
    before = tl[(tl["pkey"] == row.get("pkey")) & (tl["season"].astype(str) < str(store.current_season))]["squad"].dropna().unique().tolist() \
        if {"pkey", "season", "squad"} <= set(tl.columns) else []
    try:
        return {"items": news_cache.player(row["player"], club if isinstance(club, str) else None, store.names.get(row["player"]), before)[:limit]}
    except news.Busy as e:
        raise HTTPException(status_code=429, detail=str(e)) from e


@app.get("/methodology")
def methodology():
    return services.methodology()
