import { useEffect, useState } from "react";
import { fourOver, judge, MISTAKES, points, sameFour, shareText, type FourGame, type FourPuzzle, type Group } from "../lib/games";
import { GAMES } from "../lib/nav";
import { useDaily } from "../lib/useDaily";
import { AfterGame, GameHead } from "../components/GameParts";
import GoalDialog from "../components/GoalDialog";

/** A surname too wide for a phone button at the normal size. */
export const long = (n = "") => n.split(/[\s-]/).some((w) => w.length > 9);

/** Sixteen players, four hidden groups of four. */
export default function BackFour() {
  const d = useDaily<FourPuzzle, FourGame>("four", { tries: [] }), { puzzle } = d, { tries } = d.open;
  const [chosen, setChosen] = useState<number[]>([]), [say, setSay] = useState(""), [order, setOrder] = useState<number[] | null>(null), [cheer, setCheer] = useState(false), [shake, setShake] = useState(0);
  useEffect(() => { setChosen([]); setSay(""); setOrder(null); setCheer(false); }, [d.date]);
  const names = new Map(puzzle?.players), results = puzzle ? tries.map((t) => judge(puzzle.groups, t)) : [], marks = results.map((r) => (r.group ? "g" : "x")).join("");
  const found = results.flatMap((r) => (r.group ? [r.group] : [])), over = fourOver(marks), wrong = marks.split("x").length - 1, solved = found.length === 4;
  const missed = over && puzzle ? puzzle.groups.filter((g) => !found.includes(g)) : [], inGroup = new Set(found.flatMap((g) => g.ids)), left = (order ?? puzzle?.players.map((p) => p[0]) ?? []).filter((i) => !inGroup.has(i));
  const tap = (i: number) => { setSay(""); setChosen((c) => (c.includes(i) ? c.filter((x) => x !== i) : c.length < 4 ? [...c, i] : c)); };
  const check = () => {
    if (!puzzle || chosen.length !== 4 || over) return;
    if (tries.some((t) => sameFour(t, chosen))) { setSay("You've already tried these four."); return; }
    const { group, oneAway, real } = judge(puzzle.groups, chosen);
    if (real) { setSay("True, these four share something. But at least one of them is needed in another group. No mistake counted."); return; }
    const now = marks + (group ? "g" : "x"), end = fourOver(now);
    d.save({ tries: [...tries, chosen] }, end ? now : null);
    if (group) { setChosen([]); setSay(`Yes: ${group.label}.`); } else { setShake((n) => n + 1); setSay(oneAway ? "So close: three of these belong together." : "These four don't belong together."); }
    if (end) window.setTimeout(() => setCheer(true), 700);
  };
  const shuffle = () => setOrder([...left].map((i) => [Math.random(), i]).sort((a, b) => a[0] - b[0]).map((x) => x[1]));
  const pts = points("four", marks);
  return (
    <>
      <GameHead game="four" d={d} tone="orange" how="Find four groups of four players who have something in common. Some players fit two groups, but only one way uses all 16. Four mistakes and it's over." />
      {puzzle && (
        <section className="four" aria-label="The players">
          {found.map((g) => <Found key={g.label} g={g} names={names} tone={puzzle.groups.indexOf(g)} />)}
          {over ? missed.map((g) => <Found key={g.label} g={g} names={names} tone={puzzle.groups.indexOf(g)} missed />)
            : <div className="four-grid" key={shake} data-shake={shake > 0 || undefined}>{left.map((i) => <button key={i} type="button" aria-pressed={chosen.includes(i)} className={`${chosen.includes(i) ? "on" : ""}${long(names.get(i)) ? " long" : ""}`} onClick={() => tap(i)}>{names.get(i)}</button>)}</div>}
          <div role="status" className="four-say">{!over && say}</div>
          {!over && (
            <div className="four-bar">
              <div className="four-lives"><span aria-hidden="true">{Array.from({ length: MISTAKES }, (_, i) => <i key={i} className={i < MISTAKES - wrong ? "" : "gone"} />)}</span><span>{MISTAKES - wrong} {MISTAKES - wrong === 1 ? "mistake" : "mistakes"} left</span></div>
              <div className="four-acts">
                <button type="button" className="btn ghost" onClick={shuffle}>Shuffle</button>
                <button type="button" className="btn ghost" disabled={!chosen.length} onClick={() => setChosen([])}>Clear</button>
                <button type="button" className="btn orange" disabled={chosen.length !== 4} onClick={check}>{chosen.length === 4 ? "Check" : `Pick ${4 - chosen.length} more`}</button>
              </div>
            </div>
          )}
        </section>
      )}
      {puzzle && over && <AfterGame head={solved ? (wrong ? "All four groups found" : "All four groups, no mistakes") : `${found.length} of 4 groups found`} points={pts} text={shareText(GAMES.four.name, "four", puzzle.number, marks, d.address)} other={d.other} more={d.more} />}
      {puzzle && cheer && over && <GoalDialog won={solved} title={solved ? (wrong ? "Solved!" : "Perfect!") : "Full time"} points={pts} sum={d.g.points} other={d.other} more={d.more && { label: "Play an earlier one", go: () => { setCheer(false); d.more?.(); } }}
                                  onLogin={d.g.askLogin && (() => { setCheer(false); d.g.askLogin?.(); })} onClose={() => setCheer(false)}>{solved ? (wrong ? `All four groups with ${wrong} ${wrong === 1 ? "mistake" : "mistakes"}.` : "All four groups without a mistake.") : `You found ${found.length} of the 4 groups. The rest are on the page.`}</GoalDialog>}
    </>
  );
}

export const Found = ({ g, names, tone, missed, note }: { g: Pick<Group, "label" | "ids">; names: Map<number, string>; tone: number; missed?: boolean; note?: string }) => (
  <div className={`four-found t${tone}`}><strong>{g.label}</strong><span>{g.ids.map((i) => names.get(i)).join(", ")}</span>{(missed || note) && <small>{note ?? "Not found"}</small>}</div>
);
