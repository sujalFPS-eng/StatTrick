/* A finished round: the answer, and what each side made of it. */
import { Fragment } from "react";
import { Link } from "react-router-dom";
import { enc } from "../../lib/api";
import { right, type Pair } from "../../lib/games";
import type { Move, Played, Run } from "../../lib/match";
import type { GameKey } from "../../lib/nav";
import { Found } from "../../pages/BackFour";
import { short } from "../../pages/CleanSheet";
import { Two, valueText } from "../../pages/HigherLower";

const secs = (t: number) => `${t < 10 ? t.toFixed(1) : Math.round(t)} s`;
const last = (n = "") => n.split(" ").slice(-1)[0];
/** "✓ Sam +145, 1.0 s". run: null = still to play. */
function Side({ name, run, text }: { name: string; run: Run | null; text?: (r: Run) => string }) {
  const hit = run?.moves.filter((m) => m.ok) ?? [], at = hit[hit.length - 1];
  return <span className={`curl-chip ${run?.points ? "yes" : ""}`}><span aria-hidden="true">{!run ? "…" : run.points ? "✓" : "✖"}</span> <b>{name}</b> {!run ? "still to play" : text ? text(run) : run.points ? `+${run.points}, ${secs(at.t)}` : run.moves.length ? "wrong" : "no answer"}</span>;
}
interface Props { game: GameKey; r: Played; me: string; rival: string }

/** Right after the round, on the whole screen. */
export function Reveal({ game, r, me, rival }: Props) {
  const p = r.answer as Pair;
  if (game === "duel") return (
    <section className="duel">
      <h2>{p.question}</h2>
      <Two pair={p} picked={(r.mine.moves[0]?.g as "a" | "b" | undefined) ?? "none"} onPick={() => undefined} />
      <div className="match-sides" role="status"><Side name={me} run={r.mine} /><Side name={rival} run={r.theirs} /></div>
    </section>
  );
  return <section className="card match-reveal"><Detail game={game} r={r} me={me} rival={rival} /></section>;
}

const found = (r: Run) => (r.points ? `+${r.points}, ${secs(r.moves.find((m) => m.ok)!.t)}` : "didn't get it");
export function Detail({ game, r, me, rival }: Props) {
  const a = r.answer, sides = (text?: (x: Run) => string) => <div className="match-sides"><Side name={me} run={r.mine} text={text} /><Side name={rival} run={r.theirs} text={text} /></div>;
  if (game === "duel") {
    const p = a as Pair;
    return <><small>{p.question}{r.double && " (double points)"}</small><div className="match-pair">{(["a", "b"] as const).map((s) => <span key={s} className={right(p) === s ? "win" : ""}>{p[s].name} <b>{valueText(p.kind, p[s].value)}</b></span>)}</div>{sides()}</>;
  }
  if (game === "curler") return <><small>Player {r.n + 1}{r.double && " (double points)"}</small><h3>{a.page ? <Link to={`/player/${enc(a.page)}`}>{a.name}</Link> : a.name}</h3>{sides(found)}</>;
  if (game === "four") {
    const names = new Map(a.players), when = (run: Run | null, ids: number[]) => run?.moves.find((m) => m.ok && (m.g as number[]).every((i) => ids.includes(i)));
    const note = (who: string, m: Move | undefined, run: Run | null) => `${who}: ${m ? `+${m.pts}, ${secs(m.t)}` : run ? "not found" : "still to play"}`;
    return <div className="four">{a.groups!.map((g, i) => <Found key={g.label} g={g} names={names} tone={i} note={`${note(me, when(r.mine, g.ids), r.mine)} · ${note(rival, when(r.theirs, g.ids), r.theirs)}`} />)}</div>;
  }
  const at = (run: Run | null, i: number) => run?.moves.find((m) => m.ok && m.square === i);
  return (
    <div className="sheet both" role="table" aria-label="Both grids">
      <div role="row"><span role="cell" />{a.cols!.map((c) => <div key={c.label} role="columnheader" className="sheet-head">{short(c)}</div>)}</div>
      {a.rows!.map((row, y) => (
        <div role="row" key={row.label}>
          <div role="rowheader" className="sheet-head">{short(row)}</div>
          {a.cols!.map((c, x) => {
            const i = y * 3 + x, m = at(r.mine, i), t = at(r.theirs, i);
            return <div role="cell" key={c.label} className={`sheet-sq${m || t ? " some" : ""}`}>{m && <span><small>{me}</small><strong>{last(m.name)}</strong></span>}{t && <span><small>{rival}</small><strong>{last(t.name)}</strong></span>}{!m && !t && <span className="could">{a.could![i][1].map((n, k) => <Fragment key={n}>{k > 0 && ", "}{last(n)}</Fragment>)}</span>}</div>;
          })}
        </div>
      ))}
    </div>
  );
}
