# StatTrick ⚽ | Algorithmic Scouting & Valuation Engine

StatTrick is an end-to-end MLOps football analytics platform that identifies undervalued
talent and market inefficiencies across Europe's top 5 leagues, by unifying tactical event
data (FBref) with financial transfer valuations (Transfermarkt).

> This version is a patched rebuild. Each module's docstring lists the data, modelling and
> app fixes it carries and why each one mattered. Numbers below are regenerated from a
> live run of the patched pipeline, not hand-typed.

## Curler, the daily player puzzle

`/play` in the web app. One career drawn as a market-value line, six clues, one player a day.
`src/build_game.py` builds the calendar a year ahead (weekly data refreshes never change a published day)
and `api/game.py` serves it, plus extra players to go on with (`data/game_extra.json.gz`). Points: 100 at 15' down to 10 at 90'. To pull a wrong or unfair answer, add its FotMob id to
`data/game_blocklist.json`. A club that has no name yet goes into `data/game_clubs.json`.

Guests play without an account. An account (a name with a password or Google, no email) keeps the points on every device and shows a
friends table; friends are added with a code or a link. `api/accounts.py` makes its `game_*` tables in the app's database.
`TEST_ACCOUNTS_URL=postgresql+psycopg://...` runs `tests/test_accounts.py` on an empty Postgres instead of SQLite (it drops those tables).

**1v1 matches** (`/play/1v1`, `api/matches.py`): all four games against a friend, live or each in their own time. The questions, the clock and the points
stay on the server. In Curler you pick 3, 5 or 10 players; the API must run as one process, because matches being played live in its memory (Postgres gets a copy after every round).
`src/build_daily_games.py` writes what they draw from, `data/game_match.json.gz`.

"Continue with Google" (`api/google.py`) appears once the API has `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`. They come from an OAuth client of type
"Web application" in Google's console, with `<site address>/play/google` as an authorized redirect URI. It needs no billing. What we keep is listed on `/privacy`:
change that page when it changes.

## Core Architecture & Engine Capabilities

### 1. Fair-Value Modeling (three boosted models + our own network, out-of-fold)
The estimate is 60% the average of `XGBoost`, `LightGBM` and `CatBoost`, 40% StatTrick's own neural network, all trained on multi-season, deduplicated player
timelines to predict a player's market value from tactical output, age, position and
contract length.
* **Log-space optimisation:** targets ln(1 + value), so errors are evaluated proportionally
  rather than in flat euros.
* **Inputs:** career per-90s, each of the last three seasons on its own, FotMob match rating and chance stats,
  Understat build-up stats, age, position, league. No club name: how strong the club is goes only into the second,
  "market profile" model, whose gap to the first is the price a player's status adds.
* **Our own network** (`src/price_net.py`, plain numpy): first learns from about 6,700 player-seasons of 2022 to 2025
  with the price each player had that June, then fine-tunes on today's prices. A player's own past prices are kept out
  of the model that prices him.

  | Same held-out players | R² (log) | Average miss |
  |---|---|---|
  | Plain k-nearest neighbours | 0.49 | €9.2M |
  | Linear (ridge) | 0.74 | €6.9M |
  | Random forest | 0.77 | €6.4M |
  | Gaussian process | 0.78 | €6.4M |
  | XGBoost, LightGBM, CatBoost averaged | 0.81 | €5.6M |
  | Our network alone | 0.81 | €5.5M |
  | All together (in the app) | **0.82** | **€5.4M** |

* **Recency weighting:** derived from the calendar (not a hard-coded year), so the pipeline
  doesn't need an annual manual edit.
* **Out-of-fold predictions:** every player is scored by a model that never trained on him
  (5-fold CV), so `surplus_value_m` reflects genuine mispricing, not the model
  memorising its own training rows.
* **Conformalised quantile bands:** the 15th/85th percentile "fair value band" is calibrated
  on out-of-fold residuals so its coverage matches its nominal rate.
* **Who is in:** 1,500+ league minutes and seen in the last two seasons, or a newcomer with 450+ minutes who is
  playing this season. Newcomers get their own, wider band, a notice on their page, and no say in other players' ranks.
* **Current calibration** (`2026-12-24`, out-of-fold, 70% nominal band):

  | | Players | R² (log) | MAE | Band coverage |
  |---|---|---|---|---|
  | Regulars | 2,040 | 0.85 | €5.5M | 70% |
  | Newcomers | 384 | 0.58 | €4.7M | 70% |

  See `data/model_metrics.json` after any run.

### 2. Tactical Similarity & Cloning Index
An on-demand similarity engine (no precomputed N×N matrix) that finds statistical clones for
replacing outgoing talent or sourcing budget alternatives.
* **Profile:** 18 time-decayed per-90s (current season 1.0, then 0.85, 0.65, 0.45, 0.25, 0.10)
  plus one role stat, recency-weighted minutes per appearance, so an impact sub and an everyday
  starter with similar per-90s are less likely to be clones.
* **Minutes shrinkage:** each per-90 is pulled toward the position average by sample size
  (empirical Bayes, prior strength estimated per stat from Poisson noise), so a 1,600-minute
  player can't look like a perfect clone by chance.
* **Score:** 65% profile shape (cosine) and 35% level (distance), with stats weighted by how well they tell players
  apart from one season to the next, position weights at half
  strength (passing matters more for a fullback's clone than his aerial rate, and so on) and a
  light role weight.
* **Per-clone scores:** `Confidence` (share of the comparison resting on observed, well-sampled
  stats for both players), `Data Coverage` (observed stats only) and `Stability` (how often the
  clone stays in the target's top 10 across 40 resamples, each nudging every profile by about as
  much as its sample size allows).
* **Validation:** `python src/validate_clones.py` builds each player's profile from earlier
  seasons and checks whether his own test season (2026-27 so far, 553 players) is among its closest
  matches; results go to `data/clone_validation.json` and the app's Methodology tab.

  | Engine | Own season ranked 1st | In top 10 | Median rank |
  |---|---|---|---|
  | Original | 3.8% | 23.0% | 30 |
  | Before Dec 2026 | 3.3% | 23.7% | 29 |
  | Current settings | 9.9% | 37.6% | 17 |

  Half a season is a harder test than a full one: on 2024-25 the current settings reach 42.5% in the top 10.

* **Tuning:** the stat weights and the blend were learned on 2023-24 and 2024-25 only, so 2026-27 is a fair test.
  `python src/validate_clones.py --tune` grid-searches the blend, position emphasis and role weight. Half the position
  emphasis and a light role weight are kept on purpose: a scout wants someone who does the same job.
* **Known limits:** tactical role and team style are not modelled (per-90s are not
  possession-adjusted), so a clone from a very different side may play a different role.

### 3. Club Fit
Ranks every Big 5 club for a player: 80 means a better fit than 80 of 100 clubs.
* **Three parts** (`src/club_fit.py`): *style* (per-90 profile against the club's players in the same unit, on average
  and against the closest one), *level* (price against the unit's, and the current club's level against theirs) and
  *ties* (already in the league, played for the club before, teammates of the same nationality).
* **Weights learned from real transfers** with a conditional logit: which club was joined, among all clubs, using only
  what was known before that season. Goalkeepers are not covered.
* **Validation:** `python src/validate_fit.py` tests on later summers than it learns from (2024 to 2026, 984 moves);
  results go to `data/fit_validation.json` and the app's Methodology tab.

  | Score | Real club ranked above | Real club in the top 10% |
  |---|---|---|
  | Guessing | 50% | 10% |
  | Before Dec 2026 (style only) | 56% | 17% |
  | Style, level and league | 77% | 41% |
  | Current | 81% | 48% |

  Boosted trees, a random forest, learning-to-rank and a neural network on the same facts all land within a point or
  below, so the simple, readable model stays.

* **Known limits:** it describes the moves clubs tend to make, not whether a move works out. Squad needs, wages and
  contracts are not in it.
* **Club styles:** K-Means per position group names each unit's style (*Positional Dominance & High Tilt*, *Compact
  Low-Block & Resiliency*, *Vertical Transition & Direct Counter*, *Balanced Mid-Block & Pragmatic*) for the Gaps tab.

### 4. Automated MLOps Data Pipeline
GitHub Actions maintains a live, weekly-updating scouting database.
* **FBref ingestion** via `seleniumbase` (Undetected Chrome) under a virtual display. In
  practice Cloudflare blocks it from GitHub Actions most weeks, so the step is
  `continue-on-error`: the scraper exits non-zero instead of writing a partial file, and the
  rest of the job runs on the last good FBref data.
* **Understat** (scraped weekly) backfills xG and xA (FBref lost its Opta feed after 2024-25),
  and keeps the current season fresh when FBref is blocked: a player whose Understat minutes are
  a match or more ahead of FBref takes Understat's minutes, goals, assists, shots, xG and xA, and
  a player FBref has no row for yet is added if his earlier seasons identify him. Stats Understat
  doesn't publish keep the per-90 rate FBref last measured. Understat has shown a maintenance
  page since early November 2026.
* **FotMob** (weekly, `src/ingest_fotmob.py`) publishes Opta-based season stats as JSON for the
  Big 5 and the Champions League. Per season the pipeline uses whichever of FotMob / Understat is
  further along, and FotMob also fills shots on target, tackles, interceptions, clearances,
  blocks, saves and goals prevented for 2025-26 onward. Progressive passes / carries and aerial
  duels have no free source after 2024-25. Champions League stats go to `data/fotmob_ucl_YYZZ.csv`.
* **Market values** (weekly, `src/ingest_fotmob_values.py`): since Dec 2026 from FotMob player
  pages (SciSports' model value with a low/high band, dated history, contract end, birth date,
  club, position), because the Transfermarkt dataset paused in July 2026 and transfermarkt.com
  blocks Actions. Written in the Transfermarkt layout (`players.csv`, `player_valuations.csv.gz`)
  so the value and forecast models read it unchanged; caps carry over from the last Transfermarkt
  snapshot (`transfermarkt_players.csv`). Values differ from Transfermarkt's, so surplus values
  shift at the switch.
* **Coverage check** (`src/data_coverage.py`): every run writes `data/coverage_report.json` and a
  table in the run summary (source freshness, Champions League, market values, share of players
  with each stat), and the run fails after committing if a league's season-in-progress stats are
  more than 8 days old.
* **Fail-loud ingestion:** each stage exits non-zero on a bad scrape or a broken
  Transfermarkt schema rather than silently committing a degraded file.
* **Health gate:** the workflow reads `data/model_metrics.json` after retraining and refuses
  to commit if the database is too small or the out-of-fold R² drops below a floor.
* **Weekly cadence:** ingest → retrain → rebuild club clusters → health gate → commit, every
  Monday 04:00 UTC.
* **Tests:** `.github/workflows/tests.yml` runs `pytest` on every pull request and push to main
  (synthetic data, no database or network needed).
* **No possession adjustment:** the old "PAdj" step only rescaled columns the pipeline throws
  away, so it was removed rather than presented as adjusted data.

## Technical Stack
* **Machine Learning:** `xgboost`, `scikit-learn`, `numpy`, `pandas`
* **Data Engineering:** `seleniumbase`, `rapidfuzz`, `curl_cffi`
* **Frontend:** `streamlit`, `plotly`
* **Infrastructure:** GitHub Actions (CI/CD)

## Project Structure
```text
├── .github/workflows/
│   ├── mlops_pipeline.yml          # ingest -> retrain -> cluster -> health gate -> commit
│   └── tests.yml                   # pytest on every pull request
├── data/
│   ├── master_scouting_db.csv      # one row per qualified player, OOF-scored
│   ├── player_timeline_db.csv      # deduplicated per-season data, NaNs intact
│   ├── club_tactical_profiles.parquet  # per-club, per-position-group K-Means clusters
│   ├── players.csv                 # Transfermarkt snapshot (refreshed weekly)
│   ├── model_metrics.json          # honest OOF R²/MAE/coverage for the current build
│   ├── clone_validation.json       # out-of-sample clone check (src/validate_clones.py)
│   └── unmatched_players.csv       # qualified players the TM matcher couldn't place
├── src/
│   ├── common.py                   # name/club/league/season normalisation (single source)
│   ├── database.py                 # Postgres tables and atomic table swaps
│   ├── ingest_fbref.py             # live-season scraper (often blocked by Cloudflare in CI)
│   ├── ingest_historical.py        # multi-season scraper
│   ├── ingest_understat.py         # xG / xA backfill from Understat
│   ├── ingest_valuations.py        # Transfermarkt snapshot -> data/players.csv
│   ├── valuation_model.py          # dedup, aggregate, price match, out-of-fold value model
│   ├── price_net.py                # our own price network, and its blend with the trees
│   ├── identity.py                 # one FotMob id per person: splits namesakes, merges spellings
│   ├── market_forecast.py          # 12-month market value forecast (off: FORECASTS_ON in common.py)
│   ├── similarity_engine.py        # clone engine: shrinkage, role volume, stability
│   ├── validate_clones.py          # out-of-sample check and tuning of the clone engine
│   └── system_fit.py               # club styles per position group, and the fit lookup
│   ├── club_fit.py                 # club fit score, learned from real transfers
│   ├── validate_fit.py             # tests club fit on later summers
├── tests/
│   ├── test_similarity_engine.py   # clone engine (pytest, synthetic data, no database)
│   └── test_understat_refresh.py   # Understat fallback for stale FBref rows
├── frontend/
│   └── appsujal.py                 # Streamlit UI
├── requirements.txt
└── README.md
```

## API (new front end backend)

`api/` is a FastAPI service that serves the same data and models as the Streamlit app, for the
new front end. It reuses `src/` (clones, system fit, gap analysis) and reads Neon; nothing in the
pipeline changes.

```bash
pip install -r api/requirements.txt
DATABASE_URL=postgresql+psycopg://... uvicorn api.main:app --reload    # docs at http://localhost:8000/docs
```

**Limits** (`api/guard.py`): 300 games, logins and other sent requests per visitor per minute (`RATE_PER_MIN`) and five times as many plain reads, 1 MB per request, 300 Gemini calls a day for
everyone together (`GEMINI_PER_DAY`), and tighter ones for logging in, signing up, Chart Studio and news searches.

Deploy on Render's free plan with `render.yaml` (New > Blueprint), setting `DATABASE_URL` and
`ALLOWED_ORIGINS`. Render stops a free service after 15 minutes
without a request, and starting it again takes about a minute, so three things keep it running: the API visits
its own public address every 10 minutes, Vercel visits it every 15 (`web/api/keep-awake.js`), and
`.github/workflows/keep_api_awake.yml` does too. One service running all
month uses nearly all of Render's 750 free hours, so don't add a second free one to the same workspace.
New data loads in the background, and Vercel keeps copies of the public answers, so visitors don't wait for either.

**Chart Studio** (`POST /studio/parse`, `GET /studio/data`) turns a typed request such as
"Compare Saka and Yamal on xA and carries" into a chart spec with built-in rules (names,
surnames, close spellings, stat words). Only when the rules find no player and `GEMINI_API_KEY`
is set does it ask Gemini, and Gemini only picks names and stat ids: every number comes from
the database. Parsing is limited to `STUDIO_RATE_PER_MIN` requests per IP per minute.

**Stories** (`GET /stories`) finds the week's football stories in the data (underpriced youngsters, hot and cold
finishing, ...), each a hook sentence, a chart and a link, ready to film.

**News** (`GET /news`, `/news/roundup`, `/players/{player}/news`) reads public RSS feeds (BBC
Sport, The Guardian, Sky Sports, ESPN) and Google News, refreshed every 30 minutes, so every
item carries its outlet and a link. It is soccer only: the outlet feeds are their soccer feeds, and
`is_soccer` drops NFL and other-sport stories that a Google News search returns. With `GEMINI_API_KEY` set, `/news/roundup` adds a short
summary in which each sentence cites the numbered headlines it uses; sentences without a valid
citation are dropped.

## Web front end

`web/` is the new React + Vite front end (Matchday design) that replaces the Streamlit UI. It
calls the API above; see `web/README.md` to run or deploy it on Vercel.
