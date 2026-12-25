/** The public address, as people type it. On every shared picture. */
export const ADDRESS = "stattrick.vercel.app";
/** Who built it, and where to reach them. An empty CONTACT hides the button on /about. */
export const MAKER = "Sujal Sharma", CONTACT = "https://www.linkedin.com/in/sujalsharmaa";

export interface Place { to: string; name: string; /** What it answers, as a visitor would ask it. */ ask: string;
  /** For search engines: the page's title (under 50 letters, "| StatTrick" is added) and its description (under 160). */ title: string; about: string }
/** Every page once: the menu, the phone menu, the home page and the browser tab all read this list. */
export const PLACES = {
  players: { to: "/player", name: "Player profiles", ask: "How good are they, and what are they worth?",
    title: "Soccer player stats, prices and strengths", about: "Look up any player in Europe's top five leagues: what they are good at, what they are worth, who plays like them and the latest news." },
  compare: { to: "/compare", name: "Compare players", ask: "Who is better at what?",
    title: "Compare soccer players side by side", about: "Put up to four football players next to each other and see who is better at what: goals, passing, defending, price and more." },
  screener: { to: "/screener", name: "Find bargains", ask: "Who costs less than they should?",
    title: "Find underpriced football players", about: "Football players who cost less than their performances suggest. Filter by position, age, league and price to find your own bargains." },
  replace: { to: "/replace", name: "Find a replacement", ask: "Who plays the same way for less?",
    title: "Find a similar player for less", about: "Pick a football player and a budget, and get the players who play the most like them and cost less." },
  team: { to: "/team", name: "Squad and prices", ask: "Who is in the squad, and what do they cost?",
    title: "Football squads and what they are worth", about: "See every club in Europe's top five leagues: the squad on the pitch, what each player costs, and who is overpriced." },
  gaps: { to: "/gaps", name: "What a club needs", ask: "Where is the squad short, and who could help?",
    title: "What does your club need in the transfer market?", about: "See where a football club is short compared with the average club, and which players could fill each gap." },
  race: { to: "/ballon-dor", name: "Ballon d'Or", ask: "Who is having the best season?",
    title: "Ballon d'Or race: who is leading this season?", about: "Our Ballon d'Or ranking of the season so far, from goals, assists, team results and league strength, with every score explained." },
  studio: { to: "/studio", name: "Chart Studio", ask: "Type a question and get a chart",
    title: "Make your own football charts", about: "Type a question about any player or club in the top five leagues and get a chart. Save it as a picture or a short clip, free." },
  stories: { to: "/stories", name: "Stories", ask: "What do the numbers say this week?",
    title: "Football stories from this week's numbers", about: "The most interesting things the soccer stats show this week, each with a chart you can save and share." },
  news: { to: "/news", name: "News", ask: "What is being reported today?",
    title: "Soccer news and transfer reports today", about: "The latest soccer news and transfer reports from trusted sources, with links to every original story." },
  play: { to: "/play", name: "Play", ask: "Four quick football games, new every day",
    title: "Daily football games and quizzes", about: "Four free soccer games, new every day: guess the player, higher or lower, sort the squad and fill the grid. Climb the leaderboard." },
  versus: { to: "/play/1v1", name: "1v1", ask: "Play a friend. Same questions, same clock",
    title: "Play a friend at football games, 1v1", about: "Challenge a friend to a 1v1 at four football games. Same questions, same clock: points for being right and more for being quick. Free, no account needed." },
  shortlist: { to: "/shortlist", name: "Shortlist", ask: "The players you saved",
    title: "Your shortlist", about: "The players you saved on StatTrick." },
  how: { to: "/methodology", name: "How it works", ask: "What the numbers mean and how far to trust them",
    title: "How our player prices and scores work", about: "What every StatTrick number means, where the soccer stats come from and how far you can trust them, in plain words." },
  about: { to: "/about", name: "Who built this", ask: "The person, the method and the test results",
    title: "Built by Sujal Sharma, data scientist", about: "Who built StatTrick, how its soccer price, similar player and club fit models work, and how well they did when tested." },
  privacy: { to: "/privacy", name: "Privacy and terms", ask: "What we keep about you",
    title: "Privacy and terms", about: "What StatTrick keeps when you play or make an account, what it never asks for, and how to delete it all." },
} satisfies Record<string, Place>;

/** The games under /play. Their page lists them in this order, and "next game" follows it. */
export const GAMES = {
  curler: { to: "/play/curler", name: "Curler", ask: "Name the player from one career",
    title: "Curler: guess the football player", about: "A new mystery football player every day. Read their career, club by club, and name the player in as few guesses as you can." },
  duel: { to: "/play/higher-or-lower", name: "Higher or Lower", ask: "Ten pairs. Who is worth more, older, taller?",
    title: "Higher or Lower football game", about: "Ten pairs of soccer players a day. Who is worth more, who is older, who is taller? See how many you get right." },
  four: { to: "/play/back-four", name: "Back Four", ask: "Sort 16 players into four groups of four",
    title: "Back Four: daily football connections game", about: "Sort 16 football players into four groups of four. One puzzle a day, with one right answer." },
  sheet: { to: "/play/clean-sheet", name: "Clean Sheet", ask: "Fill the grid with players who fit both sides",
    title: "Clean Sheet: daily football grid game", about: "Fill the grid with soccer players who fit both the row and the column. A new grid every day, legends included." },
} satisfies Record<string, Place>;
export type GameKey = keyof typeof GAMES;

const P = PLACES;
export const GROUPS: { name: string; items: Place[] }[] = [
  { name: "Players", items: [P.players, P.compare, P.screener, P.replace] },
  { name: "Clubs", items: [P.team, P.gaps] },
];
export const MAIN: Place[] = [P.race, P.studio, P.stories, P.news, P.play];
export const MORE: Place[] = [P.shortlist, P.how, P.about];

export const isAt = (pathname: string, to: string) => pathname === to || pathname.startsWith(`${to}/`);
const HOME = { title: "StatTrick | Soccer stats, player prices and games", about: "Football, explained by numbers. See how good any player in Europe's top five leagues is and what they are worth, and make your own charts." };

/** What a chat shows under the link to a match. */
export const CHALLENGE = { title: "You've been challenged to a 1v1 | StatTrick", about: "Same football questions, same clock. Points for being right, and more for being quick. Tap to play, no account needed." };

export interface PageInfo { /** The address without extras, one spelling per page. */ path: string; title: string; about: string; /** Keep it out of search engines. */ hidden?: boolean }
/** What the browser tab and search engines are told about an address. It depends on the address alone, so the files
 *  written by the build (web/seo.ts) and the running app always say the same. */
export function pageInfo(pathname: string): PageInfo {
  const at = pathname.replace(/\/+$/, "") || "/";
  if (at === "/") return { path: "/", ...HOME };
  const [, kind, raw] = /^\/(player|team)\/([^/]+)$/.exec(at) ?? [];
  if (kind) try {
    const name = decodeURIComponent(raw), path = `/${kind}/${encodeURIComponent(name)}`;
    return kind === "player"
      ? { path, title: `${name}: stats, price and similar players | StatTrick`, about: `How good is ${name}? See strengths and weak spots, market price against our estimate, similar players and the latest news, all explained in plain words.` }
      : { path, title: `${name}: squad, player prices and ages | StatTrick`, about: `The ${name} squad in numbers: what each player costs, who is overpriced, who is a bargain, how old the team is and how long contracts run.` };
  } catch { /* a broken address is no page */ }
  if (at === "/play/google") return { path: at, title: "Signing in | StatTrick", about: HOME.about, hidden: true };          // where Google sends people back to
  if (/^\/play\/1v1\/[^/]+$/.test(at)) return { path: at, ...CHALLENGE, hidden: true };
  if (at === "/numbers") return { path: at, title: "Numbers | StatTrick", about: HOME.about, hidden: true };
  const place: Place | undefined = [...Object.values(GAMES), ...Object.values(PLACES)].find((p) => p.to === at);
  if (!place) return { path: at, title: "Page not found | StatTrick", about: HOME.about, hidden: true };
  return { path: at, title: `${place.title} | StatTrick`, about: place.about, hidden: at === PLACES.shortlist.to };
}
