import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { url, useApi } from "./api";
import { earlier, finish, nextGame, playKey, type DailyKey, type Plays } from "./games";
import { GAMES } from "./nav";
import { count } from "./count";
import { useGames, useToday } from "./useGames";

type Open = Plays["open"][string];
/** One day's puzzle of a game, what this browser has played of it, and where to go next. */
export function useDaily<P, O extends Open>(game: DailyKey, blank: O) {
  const g = useGames(), today = useToday(), [sp] = useSearchParams(), go = useNavigate(), asked = sp.get("date");
  // once opened, today's puzzle stays on screen through midnight
  const [opened, setOpened] = useState(today), date = asked && /^\d{4}-\d{2}-\d{2}$/.test(asked) ? asked : opened, key = playKey(game, date);
  const load = useApi<P & { date: string; number: number }>(url(`/game/daily/${game}`, { date })), puzzle = load.data?.date === date ? load.data : null;
  const cal = useApi<{ days: string[] }>(url("/game/daily/calendar")), before = earlier(cal.data?.days ?? [], g.plays, game, today, date);
  const open = (g.plays.open[key] as O | undefined) ?? blank;
  return {
    g, date, today, puzzle, load, open, result: g.plays.results[key] ?? null,
    title: puzzle ? `${puzzle.number > 0 ? `#${puzzle.number}` : "Practice"}, ${new Date(`${date}T12:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "long" })}` : "",
    daily: date === today, stale: date !== today && !asked, refresh: () => setOpened(today),
    /** Saves the move and, when it ends the game, the result. */
    save: (next: O, marks: string | null) => {
      if (marks !== null) count(`game:${game}`);
      g.keepPlays((p) => {
        const { [key]: _, ...rest } = p.open, moved = { ...p, open: { ...rest, [key]: next } };
        return marks === null ? moved : finish(moved, game, date, marks, today);
      });
    },
    other: nextGame(g.done(today), game),
    more: before ? () => { go(`${GAMES[game].to}?date=${before}`); window.scrollTo(0, 0); } : null,
    address: `${window.location.host}${GAMES[game].to}${date === today ? "" : `?date=${date}`}`,
  };
}
