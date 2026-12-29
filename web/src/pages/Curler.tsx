import { useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { API_URL, enc, url, useApi } from "../lib/api";
import { fetchFor, START_MS } from "../lib/timed";
import {
  closest, isExtra, letter, marks, minute, nextExtra, over, play, POINTS, points as pointsOf, puzzleName, season, SEASON, shareText, stats, streak, titleFor, trophyText, TURNS,
  type Answer, type Candidate, type Clue, type Early, type Game, type Guess, type HonoursClue, type LineClue, type Puzzle, type Result, type Save, type SeasonClue, type TurnResult,
} from "../lib/curler";
import { loadAccount } from "../lib/account";
import { nextGame } from "../lib/games";
import { count as tally } from "../lib/count";
import { ADDRESS, type GameKey } from "../lib/nav";
import { useGames, useToday } from "../lib/useGames";
import { eur, season as seasonName } from "../lib/format";
import { CareerLine, CareerSpells, ClueLines, type ChartProps } from "../components/charts";
import ChartCard from "../components/ChartCard";
import GoalDialog from "../components/GoalDialog";
import GuessBox from "../components/GuessBox";
import PlayerBar from "../components/PlayerBar";
import PageHeader from "../components/PageHeader";
import { ErrorBox, Skeleton } from "../components/Status";
import { ShareContext, type ShareSpec } from "../components/share/types";

const SOURCE = "Market value: FotMob estimates, not transfer fees", GROUPS: Record<string, string> = { GK: "Goalkeeper", DEF: "Defender", MID: "Midfielder", FWD: "Forward" };
const LEGEND = "Games and goals in the league: Wikidata";
const day = (iso: string, o: Intl.DateTimeFormatOptions = { day: "numeric", month: "long" }) => new Date(`${iso}T12:00:00`).toLocaleDateString("en-GB", o);
const count = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
const last = (n: string) => n.split(" ").slice(-1)[0];
const find = <K extends Clue["kind"]>(cs: Clue[], kind: K) => cs.find((c) => c.kind === kind) as Extract<Clue, { kind: K }> | undefined;
const footText = (f: string) => (f === "both" ? "two-footed" : `${f}-footed`);
const honoursText = (c: HonoursClue) => (!c.trophies ? "" : c.trophies.length ? trophyText(c.trophies, 4) : "No major trophies yet");
/** The career as a picture: a price line, or for a legend the spells at clubs. */
export function Career({ line, name, clubs, ghost, ...size }: ChartProps & { line: LineClue; name: string; clubs?: (string | null)[]; ghost?: Guess | null }) {
  return line.spells ? <CareerSpells name={name} spells={line.spells} clubs={clubs} {...size} /> : <CareerLine name={name} points={line.points} moves={line.moves} clubs={clubs} ghost={ghost} {...size} />;
}
const pathText = (c: { clubs: (string | null)[]; early?: Early }) => [...(c.early ?? []), ...c.clubs].map((x) => x ?? "?").join(" → ");

export default function Curler() {
  const today = useToday(), [sp] = useSearchParams(), asked = sp.get("date");
  // once opened, today's puzzle stays on screen through midnight
  const [opened, setOpened] = useState(today), date = asked && /^(\d{4}-\d{2}-\d{2}|x-[0-9a-f]{8})$/.test(asked) ? asked : opened;
  const g = useGames(), { save, keep } = g;
  const game = save.games[date], fetched = useApi<Puzzle>(game ? null : url("/game/puzzle", { date })), puzzle = game?.puzzle ?? (fetched.data?.date === date ? fetched.data : null);
  const run = streak(save.results, today), form = season(save.results), sum = g.points;
  const cal = useApi<Calendar>(url("/game/calendar")), go = useNavigate(), next = nextKey(cal.data, save);
  const more = next ? () => { go(`/play/curler?date=${next}`); window.scrollTo(0, 0); } : null;
  const now = game ?? (puzzle ? { puzzle, turns: [], daily: date === today } : null);
  return (
    <>
      <PageHeader title="Curler" eyebrow={puzzle ? (isExtra(date) ? "Extra time · Earns points" : `${puzzleName(puzzle.number)}, ${day(date)}${date === today ? "" : " · Training"}`) : "The daily player puzzle"} tone="pitch" motif="corner"
                  finding={save.seen ? undefined : "One career in one picture. Name the player."}
                  actions={<div className="curl-run">
                    <div><b>{run.now}</b><span>day streak</span></div>
                    {run.subs > 0 && <div title="A substitute covers one missed day by itself"><b>{run.subs}</b><span>{run.subs === 1 ? "substitute" : "substitutes"}</span></div>}
                    <div><b>{sum.toLocaleString("en-GB")}</b><span>points</span></div>
                    <div><b>{form.played}<small>/{SEASON}</small></b><span>season games</span></div>
                  </div>} />
      <PlayerBar g={g} game="curler" />
      {!game && date === today && save.results[date] && <div className="notice good" role="status">You've already finished today's puzzle. You can play it again, but your first result counts.</div>}
      {run.covered && <div className="notice good" role="status">You missed a day, so your substitute came on. Your {run.now}-day streak is safe.</div>}
      {date !== today && !asked && <div className="notice good" role="status">A new day, a new player. <button type="button" className="link-btn" onClick={() => setOpened(today)}>Play today's puzzle</button></div>}
      {fetched.error && !puzzle && (/No puzzle|extra puzzle/.test(fetched.error) ? <div className="notice">There's no such puzzle. <Link to="/play/curler">Play today's</Link></div> : <ErrorBox error={fetched.error} retry={fetched.retry} />)}
      {!now && !fetched.error && <Skeleton shape="chart" height={360} what="Loading the puzzle" />}
      {now && <Pitch key={date} game={now} save={save} keep={keep} today={today} run={run.now} sum={sum} other={nextGame(g.done(today), "curler")} more={more} onLogin={g.askLogin} />}
      <Archive cal={cal.data} today={today} date={date} results={save.results} open={save.games} />
    </>
  );
}

interface Calendar { launch: string; days: string[]; extra: string[] }
/** Changes only when a puzzle is opened or finished, so the button always leads to the same place. */
function nextKey(cal: Calendar | null, save: Save): string | null {
  const opened = Object.keys(save.games).filter(isExtra).length + Object.keys(save.results).filter(isExtra).length;
  return useMemo(() => (cal ? nextExtra(cal.extra ?? [], save) : null), [cal, opened]);      // eslint-disable-line react-hooks/exhaustive-deps
}

function Pitch({ game, save, keep, today, run, sum, other, more, onLogin }: { game: Game; save: Save; keep: (f: (s: Save) => Save) => void; today: string; run: number; /** All points, every game. */ sum: number; other: GameKey | null; more: (() => void) | null; onLogin: (() => void) | null }) {
  const { puzzle, turns } = game, date = puzzle.date, players = useApi<Candidate[]>(url("/game/players"));
  const [busy, setBusy] = useState(false), [err, setErr] = useState(""), [cheer, setCheer] = useState(false), lock = useRef(false), results = useRef<HTMLDivElement>(null);
  const done = over(game), answer = turns[turns.length - 1]?.answer ?? null, turnNo = turns.length + 1;
  const clues: Clue[] = [puzzle.clue, ...turns.flatMap((t) => (t.clue ? [t.clue] : []))], line = puzzle.clue;
  const guesses = turns.flatMap((t) => (t.guess ? [t.guess] : [])), latest = turns[turns.length - 1]?.guess ?? null;
  const full = answer?.clues ?? clues, path = find(full, "mates") ?? find(full, "path");

  const take = async (guess: number | null) => {
    if (lock.current || done) return;                                   // a double tap is one turn
    lock.current = true; setBusy(true); setErr("");
    try {
      const r = await fetchFor(START_MS, `${API_URL}/game/turn`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ date, turn: turnNo, guess }) });
      if (!r.ok) throw new Error(String(r.status));
      const t = (await r.json()) as TurnResult;
      keep((s) => play({ ...s, games: { ...s.games, [date]: s.games[date] ?? game }, seen: true }, date, t));
      if (t.answer) { setCheer(true); tally("game:curler"); }
    } catch { setErr("We can't reach the game. Your progress is saved and no turn was used. Try again in a few seconds."); }
    finally { lock.current = false; setBusy(false); }
  };
  const live = latest ? `Not ${latest.name}. The mystery player is ${latest.chips.age === "same" ? "born in the same year" : latest.chips.age}.` : turns.length ? "New clue." : "";
  return (
    <>
      <Clock turns={turns} done={done} />
      {!save.seen && !turns.length && <p className="curl-how">{line.spells ? "A legend this time: each bar is a spell at a club, with league games and goals." : "The line shows one player's market price through their career."} You have six guesses, and each wrong guess or skip shows a new clue. The earlier you get it, the more points: 100 at 15', 10 at 90'.</p>}
      {!done && (
        <div className="curl-bar">
          {err && <div className="notice" role="alert">{err}</div>}
          {players.error && <div className="notice" role="alert">The player list didn't load. <button type="button" className="link-btn" onClick={players.retry}>Try again</button></div>}
          <div className="curl-row">
            <GuessBox list={players.data ?? []} busy={busy} tried={guesses.map((g) => g.id)} onGuess={take} />
            <button type="button" className="btn ghost" disabled={busy} onClick={() => take(null)}>{turnNo >= TURNS ? "Give up" : <span>Skip<span className="wide">, next clue</span></span>}</button>
          </div>
        </div>
      )}
      {done && answer && <div ref={results} tabIndex={-1} className="curl-end"><FullTime game={game} answer={answer} today={today} save={save} run={run} more={more} /></div>}
      {cheer && answer && <CurlerEnd game={game} answer={answer} run={run} sum={sum} other={other} more={more} onLogin={onLogin && (() => { setCheer(false); onLogin(); })} onClose={() => { setCheer(false); requestAnimationFrame(() => results.current?.focus()); }} />}
      <div className="curl-grid">
        <ChartCard className="curl-chart" title={answer ? answer.name : "Who is this?"} question={answer ? line.spells ? "The career, club by club." : path?.early?.length ? "The clubs since the line starts. Earlier ones are in the clues." : "The career, club by club." : `${line.spells ? "A legend. " : ""}${line.position}. ${count(line.moves.length, "spell")} at ${path ? "the clubs below" : (line.spells ? "clubs, numbered from the first to the last" : "different clubs, numbered below the line")}.`} source={line.spells ? `${LEGEND}. Short loans can be missing.` : `${SOURCE}. Trophies: FotMob. The line starts in 2015 or later. Short loans and some first clubs can be missing.`}>
          <Career name={answer?.name ?? "Mystery player"} line={line} clubs={path?.clubs} ghost={done || !latest?.points.length ? null : latest} />
        </ChartCard>
        <section className="card curl-clues" aria-label="Clues">
          <h2>{done ? "The clues" : `Clue ${clues.length} of ${TURNS}`}</h2>
          <ol>{(done ? full : clues).map((c, i) => <ClueRow key={i} clue={c} at={i + 1} fresh={!done && i > 0 && i === clues.length - 1} />).reverse()}</ol>
        </section>
        {guesses.length > 0 && <section className="card curl-guesses"><h2>{guesses.length === 1 ? "Your guess" : "Your guesses"}</h2>{[...guesses].reverse().map((g) => <GuessRow key={g.id} g={g} />)}</section>}
      </div>
      <div role="status" className="sr-only">{!done && live}</div>
    </>
  );
}

function CurlerEnd({ game, answer, run, sum, other, more, onLogin, onClose }: { game: Game; answer: Answer; run: number; sum: number; other: GameKey | null; more: (() => void) | null; onLogin: (() => void) | null; onClose: () => void }) {
  const m = marks(game), won = m.endsWith("g"), pts = pointsOf(m);
  return (
    <GoalDialog won={won} title={won ? `Goal! It's ${answer.name}` : `Full time. It was ${answer.name}`} points={pts} sum={sum} other={other} onLogin={onLogin} onClose={onClose}
                more={more && { label: "Play another player", go: more }} note={more && game.daily ? "Extra players earn points too. Your next daily puzzle comes at midnight." : undefined}>
      {won ? `Found in the ${minute(m.length)}th minute.` : game.daily ? "Your streak is safe: finishing the puzzle is enough." : "You'll get the next one."}{game.daily && run > 1 ? ` ${run} days in a row.` : ""}
    </GoalDialog>
  );
}

const WORD = { x: "wrong guess", s: "skipped", g: "found" } as Record<string, string>;
/** Six quarters of an hour. Colour never stands alone: each part carries its mark. */
function Clock({ turns, done }: { turns: TurnResult[]; done: boolean }) {
  const m = turns.map((t) => (t.correct ? "g" : t.guess ? "x" : "s"));
  return (
    <ol className="curl-clock" aria-label="Match clock">
      {Array.from({ length: TURNS }, (_, i) => {
        const now = !done && i === turns.length;
        return <li key={i} className={`${m[i] ? `is-${m[i]}` : now ? "is-now" : ""}${i === 3 ? " half" : ""}`} aria-current={now ? "step" : undefined}><b>{minute(i + 1)}'</b><span aria-hidden="true">{m[i] ? { x: "✖", s: "⏭", g: "⚽" }[m[i]] : <>{POINTS[i]}<span className="wide"> pts</span></>}</span><span className="sr-only">{WORD[m[i]] ?? (now ? "now" : "")}</span></li>;
      })}
    </ol>
  );
}

export function ClueRow({ clue: c, at, fresh, plain }: { clue: Clue; at: number; fresh: boolean; /** In a 1v1: the clue's number instead of the minute. */ plain?: boolean }) {
  const [title, body]: [string, ReactNode] = c.kind === "line" ? ["Position", c.position]
    : c.kind === "honours" ? [c.trophies ? "Country and trophies" : "Country", <>{c.country}{c.trophies && <Trophies won={c.trophies} />}</>]
    : c.kind === "path" ? ["Clubs, with one hidden", <><Before clubs={c.early} /><Path clubs={c.clubs} /></>]
    : c.kind === "season" ? [c.season ? "Best league season, national team and height" : "National team and height", <SeasonText c={c} />]
    : c.kind === "mates" ? [c.teammates.length ? "Famous teammates, and the clubs" : "The clubs", <>{c.teammates.join(", ")}<Before clubs={c.early} /><Path clubs={c.clubs} /></>]
    : [c.shirt ? "Initials and shirt number" : "Initials", <>{c.initials}{c.shirt && <span className="curl-shirt">{c.shirt}</span>}</>];
  return <li className={fresh ? "fresh" : ""}><span className="at">{plain ? at : `${minute(at)}'`}</span><div><small>{title}</small><div className="what">{body}</div></div></li>;
}
const Trophies = ({ won }: { won: [string, number][] }) => (won.length === 0 ? <div className="muted small">No major trophies yet</div>
  : <ul className="curl-won">{won.slice(0, 8).map(([n, k]) => <li key={n}><span aria-hidden="true">🏆</span> {n}{k > 1 && <b><span aria-hidden="true">×</span><span className="sr-only">won </span>{k}<span className="sr-only"> times</span></b>}</li>)}{won.length > 8 && <li>and {won.length - 8} more</li>}</ul>);
const Before = ({ clubs }: { clubs?: Early }) => (clubs === null ? <p className="muted small curl-before">Clubs before the line starts: not in our data</p> : !clubs?.length ? null
  : <p className="small curl-before"><span className="muted">Before the line starts:</span> {clubs.map((c) => c ?? "?").join(", ")}</p>);
const Path = ({ clubs }: { clubs: (string | null)[] }) => <ol className="curl-path">{clubs.map((c, i) => <li key={i} className={c ? "" : "hidden"}><i>{i + 1}</i>{c ?? "?"}{!c && <span className="sr-only"> hidden</span>}</li>)}</ol>;
const SeasonText = ({ c }: { c: SeasonClue }) => (c.season === null ? <>{count(c.caps, "game")} for their country, {count(c.intl_goals, "international goal")}<br /><span className="muted small">{c.height} cm</span></> : <>{seasonName(c.season)}: {count(c.games!, "game")}, {c.goals || c.assists ? `${count(c.goals!, "goal")}, ${count(c.assists!, "assist")}` : `${c.minutes!.toLocaleString("en-GB")} minutes`}<br /><span className="muted small">{c.caps ? `${count(c.caps, "game")} for their country, ${count(c.intl_goals, "international goal")}` : "Has not played for their country"} (June 2026) · {c.height} cm, {footText(c.foot!)}</span></>);

export function GuessRow({ g }: { g: Guess }) {
  const c = g.chips, chip = (ok: boolean | null, text: string) => <span className={`curl-chip ${ok === null ? "" : ok ? "yes" : "no"}`}><span aria-hidden="true">{ok === null ? "–" : ok ? "✓" : "✖"}</span> {text}</span>;
  return (
    <div className="curl-guess">
      <strong>{g.name}</strong>
      <div className="chips">
        {c.age === "same" ? chip(true, "Same birth year") : <span className="curl-chip age"><span aria-hidden="true">{c.age === "older" ? "↑" : "↓"}</span> Mystery player is {c.age}</span>}
        {chip(c.position, c.position === null ? "Position unknown" : c.position ? `Also a ${GROUPS[c.group!].toLowerCase()}` : `Not a ${GROUPS[c.group!].toLowerCase()}`)}
        {chip(c.country, c.country === null ? "Country unknown" : c.country ? `Also ${c.country_name}` : `Not ${c.country_name}`)}
        {chip(c.club, c.club ? "A club in common" : "No club in common")}
      </div>
    </div>
  );
}

/** The result, what to do with it, and when the next one starts. */
function FullTime({ game, answer, today, save, run, more }: { game: Game; answer: Answer; today: string; save: Save; run: number; more: (() => void) | null }) {
  const { puzzle } = game, m = marks(game), pts = pointsOf(m), won = m.endsWith("g"), line = answer.clues[0] as LineClue, share = useContext(ShareContext);
  const [copied, setCopied] = useState(""), st = stats(save.results), se = season(save.results), near = closest(game.turns);
  const peak = line.points.length ? line.points.reduce((a, b) => (b[1] > a[1] ? b : a)) : null, now = line.points[line.points.length - 1];
  const total = (k: "games" | "goals") => (line.spells ?? []).reduce((a, s) => a + s[k], 0);
  const address = `${window.location.host}/play/curler${puzzle.date === today ? "" : `?date=${puzzle.date}`}`, text = shareText(puzzle.number, m, puzzle.date === today ? run : 0, address);
  const send = async () => {
    if (matchMedia("(pointer: coarse)").matches && navigator.share) { try { await navigator.share({ text }); return; } catch (e) { if ((e as Error).name === "AbortError") return; } }
    try { await navigator.clipboard.writeText(text); setCopied("yes"); } catch { setCopied("no"); }
  };
  const head = won ? (letter(m) === "W" ? `Top corner! ${answer.name} in the ${minute(m.length)}th minute.` : `Late equaliser. ${answer.name} in the ${minute(m.length)}th minute.`) : `Full time. It was ${answer.name}.`;
  const max = Math.max(1, ...st.byTurn);
  return (
    <section className="card night curl-result">
      <div className="curl-said">
        <h2>{head}</h2>
        <p>{won ? `${pts} points. ` : game.daily ? "No points today, but your streak is safe. " : "No points this time. "}
          {!peak ? `${count(total("games"), "league game")} and ${count(total("goals"), "goal")} in a career of ${count(line.spells?.length ?? 0, "spell")}` : <>Worth {eur(now[1])} now{peak[1] > now[1] * 1.05 ? `, down from a peak of ${eur(peak[1])} in ${new Date(peak[0]).getUTCFullYear()}` : ", close to the highest value so far"}</>}.</p>
        <div className="curl-acts">
          <button type="button" className="btn orange" onClick={send}>{copied === "yes" ? "Copied" : "Share your result"}</button>
          {more && <button type="button" className="btn light" onClick={more}>Play another player</button>}
          {answer.page && <Link className="btn light" to={`/player/${enc(answer.page)}`}>See the player page</Link>}
          {answer.page && <Link className="btn light" to={near?.page ? `/studio?player=${enc(answer.page)}&player=${enc(near.page)}&chart=butterfly&shared=1` : `/studio?player=${enc(answer.page)}&chart=pizza&shared=1`}>{near?.page ? `Compare with ${last(near.name)}` : "Chart their strengths"}</Link>}
          <Link className="btn light" to="/play#leaderboard">{loadAccount() ? "World leaderboard" : "See where you'd rank in the world"}</Link>
        </div>
        <div role="status" className="small">{copied === "yes" ? "Your result is copied, without the name. Paste it in a chat." : copied === "no" ? <>Copy this: <textarea readOnly rows={3} value={text} aria-label="Your result" onFocus={(e) => e.target.select()} /></> : ""}</div>
        {share && <div className="curl-video"><span className="small">Make a video:</span>
          <button type="button" className="chip ghost" onClick={() => share(challenge(puzzle, answer))}>Challenge, no name</button>
          <button type="button" className="chip ghost" onClick={() => share(reveal(puzzle, answer))}>Reveal, with the name</button></div>}
      </div>
      <div className="curl-side">
        <Countdown today={today} />
        {st.played > 0 && (
          <>
            <dl><div><dt>Played</dt><dd>{st.played}</dd></div><div><dt>Found</dt><dd>{Math.round((100 * st.solved) / st.played)}%</dd></div><div><dt>Best streak</dt><dd>{streak(save.results, today).best}</dd></div></dl>
            <div className="curl-bars" role="img" aria-label={`Found in minute: ${st.byTurn.map((n, i) => `${minute(i + 1)}, ${n} times`).join("; ")}`}>
              {st.byTurn.map((n, i) => <div key={i} className={won && game.daily && i === m.length - 1 ? "on" : ""}><span>{minute(i + 1)}'</span><i style={{ width: `${Math.max(6, (100 * n) / max)}%` }}>{n}</i></div>)}
            </div>
            <p className="small">{se.title ? `Season ${se.number} is over: ${se.points} points, ${se.title}.` : `Season ${se.number}: ${count(se.points, "point")} from ${count(se.played, "game")}. At this rate: ${titleFor((se.points / se.played) * SEASON)}.`} Form {se.form.map((f, i) => <b key={i} className={`curl-form ${f}`}>{f}</b>)}</p>
          </>
        )}
      </div>
    </section>
  );
}

function Countdown({ today }: { today: string }) {
  const [left, setLeft] = useState("");
  useEffect(() => {
    const tick = () => { const n = new Date(), s = Math.max(0, Math.floor((new Date(n.getFullYear(), n.getMonth(), n.getDate() + 1).getTime() - n.getTime()) / 1000)); setLeft([s / 3600, (s / 60) % 60, s % 60].map((v) => String(Math.floor(v)).padStart(2, "0")).join(":")); };
    tick();
    const id = setInterval(tick, 1000);
    return () => clearInterval(id);
  }, [today]);
  return <div className="curl-next"><span>Next daily player in</span><b role="timer">{left}</b></div>;
}

/* ---------- videos ---------- */
const base = (p: Puzzle) => ({ source: p.clue.spells ? LEGEND : "Market value: FotMob estimates", path: `/play/curler?date=${p.date}` });
const slim = (p: ChartProps, share: number) => ({ ...p, height: Math.round((p.height ?? 700) * share) });
/** The first three clues and no name anywhere: not in the picture, the file name or the link. */
function challenge(p: Puzzle, a: Answer): ShareSpec {
  const line = a.clues[0] as LineClue, honours = find(a.clues, "honours")!, path = find(a.clues, "path")!;
  return { ...base(p), hook: "Can you name this player in 3 clues?", endLine: `Play Curler: ${ADDRESS}`, fileName: `curler-${p.date}`,
    render: (r) => {
      const drawn = Math.min(1, r.progress / 0.5);
      return <><Career name="Mystery player" line={line} {...slim(r, 0.56)} progress={drawn} /><ClueLines from={0.5} {...r} height={undefined} lines={[{ label: "Clue 2", text: [`${line.position}, ${honours.country}`, honoursText(honours)].filter(Boolean).join(". ") }, { label: "Clue 3: the clubs, one hidden", text: pathText(path) }]} /></>;
    } };
}
function reveal(p: Puzzle, a: Answer): ShareSpec {
  const line = a.clues[0] as LineClue, path = find(a.clues, "mates")!;
  return { ...base(p), hook: `It was ${a.name}`, endLine: `Play Curler: ${ADDRESS}`, fileName: `curler-${p.date}-reveal`,
    render: (r) => <><Career name={a.name} line={line} clubs={path.clubs} {...slim(r, 0.66)} progress={Math.min(1, r.progress / 0.7)} /><ClueLines from={0.7} {...r} height={undefined} lines={[{ label: "The clubs", text: pathText(path) }]} /></> };
}

/** Every puzzle so far. Old ones never touch the streak. */
function Archive({ cal, today, date, results, open }: { cal: Calendar | null; today: string; date: string; results: Record<string, Result>; open: Record<string, Game> }) {
  const [all, setAll] = useState(false);
  const days = useMemo(() => [...(cal?.days ?? [])].filter((d) => d < today).reverse(), [cal, today]);
  if (!cal || !days.length) return null;
  const n = (d: string) => Math.round((Date.parse(d) - Date.parse(cal.launch)) / 86_400_000) + 1;
  return (
    <section className="card">
      <h2>Training ground</h2>
      <p className="muted" style={{ margin: 0 }}>Earlier puzzles, for practice. They earn points, but don't count for your streak or season.</p>
      <div className="curl-days">
        {date !== today && <Link className="curl-day now" to="/play/curler"><b>Today</b><span>Play today's puzzle</span></Link>}
        {(all ? days : days.slice(0, 14)).map((d) => {
          const r = results[d]?.marks;
          return <Link key={d} className={`curl-day${d === date ? " on" : ""}`} aria-current={d === date ? "page" : undefined} to={`/play/curler?date=${d}`}><b>{puzzleName(n(d))}</b><span>{day(d, { weekday: "short", day: "numeric", month: "short" })}</span><span className="res">{r ? (r.endsWith("g") ? `⚽ ${minute(r.length)}'` : "Not found") : open[d]?.turns.length ? "In progress" : "Not played"}</span></Link>;
        })}
      </div>
      {!all && days.length > 14 && <button type="button" className="btn-sm" style={{ alignSelf: "flex-start" }} onClick={() => setAll(true)}>Show all {days.length}</button>}
    </section>
  );
}
