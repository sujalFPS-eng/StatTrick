export interface Place { to: string; name: string; /** What it answers, as a visitor would ask it. */ ask: string }
/** Every page once: the menu, the phone menu, the home page and the browser tab all read this list. */
export const PLACES = {
  players: { to: "/player", name: "Player profiles", ask: "How good are they, and what are they worth?" },
  compare: { to: "/compare", name: "Compare players", ask: "Who is better at what?" },
  screener: { to: "/screener", name: "Find bargains", ask: "Who costs less than they should?" },
  replace: { to: "/replace", name: "Find a replacement", ask: "Who plays the same way for less?" },
  team: { to: "/team", name: "Squad and prices", ask: "Who is in the squad, and what do they cost?" },
  gaps: { to: "/gaps", name: "What a club needs", ask: "Where is the squad short, and who could help?" },
  race: { to: "/ballon-dor", name: "Ballon d'Or", ask: "Who is having the best season?" },
  studio: { to: "/studio", name: "Chart Studio", ask: "Type a question and get a chart" },
  stories: { to: "/stories", name: "Stories", ask: "What do the numbers say this week?" },
  news: { to: "/news", name: "News", ask: "What is being reported today?" },
  play: { to: "/play", name: "Play", ask: "Four quick football games, new every day" },
  shortlist: { to: "/shortlist", name: "Shortlist", ask: "The players you saved" },
  how: { to: "/methodology", name: "How it works", ask: "What the numbers mean and how far to trust them" },
} satisfies Record<string, Place>;

/** The games under /play. Their page lists them in this order, and "next game" follows it. */
export const GAMES = {
  curler: { to: "/play/curler", name: "Curler", ask: "Name the player from one career" },
  duel: { to: "/play/higher-or-lower", name: "Higher or Lower", ask: "Ten pairs. Who is worth more, older, taller?" },
  four: { to: "/play/back-four", name: "Back Four", ask: "Sort 16 players into four groups of four" },
  sheet: { to: "/play/clean-sheet", name: "Clean Sheet", ask: "Fill the grid with players who fit both sides" },
} satisfies Record<string, Place>;
export type GameKey = keyof typeof GAMES;

const P = PLACES;
export const GROUPS: { name: string; items: Place[] }[] = [
  { name: "Players", items: [P.players, P.compare, P.screener, P.replace] },
  { name: "Clubs", items: [P.team, P.gaps] },
];
export const MAIN: Place[] = [P.race, P.studio, P.stories, P.news, P.play];
export const MORE: Place[] = [P.shortlist, P.how];

export const isAt = (pathname: string, to: string) => pathname === to || pathname.startsWith(`${to}/`);
/** The name for the browser tab: a player's or club's own, else the page's. */
export function pageTitle(pathname: string) {
  const own = /^\/(?:player|team)\/([^/]+)/.exec(pathname)?.[1];
  let name = [...Object.values(GAMES), ...Object.values(PLACES)].find((p) => isAt(pathname, p.to))?.name;
  try { if (own) name = decodeURIComponent(own); } catch { /* a broken address keeps the page's name */ }
  if (!name && pathname !== "/") name = "Page not found";
  return name ? `${name} | StatTrick` : "StatTrick | Football, explained by numbers";
}
