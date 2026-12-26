import { createContext, useContext, useEffect, useLayoutEffect, useRef, useState } from "react";

/** Every chart takes these. Leave them out on a page; the video export sets them all. */
export interface ChartProps {
  /** Draw at this many px instead of the container's width. Also makes the chart static: no tooltip or keyboard. */
  width?: number;
  /** Plot height in px, for charts with a free shape (scatter, bubble, treemap, lines). Others grow with their rows. */
  height?: number;
  /** Scales text and marks together: 1 on screen, about 2.4 at 1080px so 12px text becomes 28px. */
  fontScale?: number;
  /** 0 to 1: how far the bars have grown. Animates by itself on first draw when left out. */
  progress?: number;
}

export interface ChartTheme {
  ink: string; ink2: string; grid: string; axis: string; surface: string; context: string; track: string; soft: string;
  under: string; over: string; underTint: string; overTint: string; neutral: string;
  pitch: string; pitchLine: string; series: string[];
}
/* Hex values, not CSS variables: a serialised SVG has no stylesheet. Series pass the colour-blind validator on both surfaces. */
export const LIGHT: ChartTheme = {
  ink: "#0E1424", ink2: "#3C4459", grid: "#DCE1EA", axis: "#8A93A8", surface: "#FFFFFF", context: "#B7BDCB", track: "#EEF1F6", soft: "#D5DDFB",
  under: "#2448E0", over: "#C25400", underTint: "#8FA4F5", overTint: "#F2A272", neutral: "#E6E9F0",
  pitch: "#EAF1EE", pitchLine: "#C3D3CC", series: ["#2448E0", "#D9590A", "#0F8F6F", "#1C9CD8", "#8A3FD1"],
};
export const NIGHT: ChartTheme = {
  ink: "#FFFFFF", ink2: "#C3CADB", grid: "#2A3247", axis: "#8A93A8", surface: "#0E1424", context: "#5B6478", track: "#1C2438", soft: "#2B3A75",
  under: "#4C6BEB", over: "#DE6A20", underTint: "#8FA4F5", overTint: "#F2A272", neutral: "#C3CADB",
  pitch: "#172A2A", pitchLine: "#35504C", series: ["#4C6BEB", "#DE6A20", "#178F70", "#2BA6DE", "#A668E6"],
};
export const DARK_TEXT = "#0E1424";              // on tints, in both themes
export const ChartThemeContext = createContext<ChartTheme>(LIGHT);

/** Player colours, fixed order. The 5th is only for the race stack. */
export const SERIES = LIGHT.series;
export const FONT = "Inter, system-ui, sans-serif";

/** The element's width in px, kept up to date. */
export function useWidth<T extends HTMLElement>(fallback = 640) {
  const ref = useRef<T>(null);
  const [w, setW] = useState(fallback);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const set = () => el.clientWidth && setW(el.clientWidth);
    set();
    const ro = new ResizeObserver(set);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, w] as const;
}

const still = () => typeof matchMedia === "undefined" || matchMedia("(prefers-reduced-motion: reduce)").matches;
function useGrow(given: number | undefined): number {
  const [g, setG] = useState(() => (given === undefined && !still() ? 0 : 1));
  useEffect(() => {
    if (given !== undefined || still()) return;
    let id = 0, t0 = 0;
    const step = (t: number) => { t0 ||= t; const p = Math.min(1, (t - t0) / 300); setG(1 - (1 - p) ** 3); if (p < 1) id = requestAnimationFrame(step); };
    id = requestAnimationFrame(step);
    return () => cancelAnimationFrame(id);
  }, []);                                        // eslint-disable-line react-hooks/exhaustive-deps -- first draw only
  return given ?? g;
}

export interface Chart { ref: React.RefObject<HTMLDivElement | null>; W: number; H?: number; scale: number; fixed: boolean; theme: ChartTheme; grow: number; /** Opacity of the printed numbers: they appear as the bars arrive, so a clip keeps its answer for a second. */ reveal: number }
/** Size, theme and animation for one chart. W and H are in chart units: already divided by fontScale, so draw text at its normal size. */
export function useChart({ width, height, fontScale = 1, progress }: ChartProps): Chart {
  const [ref, auto] = useWidth<HTMLDivElement>();
  const [, redraw] = useState(0);
  useEffect(() => { let on = true; document.fonts?.ready.then(() => on && redraw(1)); return () => { on = false; }; }, []);   // labels were measured in the fallback font
  const fixed = width !== undefined, grow = useGrow(progress ?? (fixed ? 1 : undefined));
  return { ref, W: Math.max(220, (width ?? auto) / fontScale), H: height && height / fontScale, scale: fontScale, fixed,
    theme: useContext(ChartThemeContext), grow, reveal: Math.min(1, Math.max(0, (grow - 0.7) / 0.3)) };
}

/** A page chart's height: `base`, and more on wide screens, so a line across a monitor isn't a flat ribbon. */
export const roomy = (W: number, base: number) => base + Math.min(180, Math.max(0, (W - 800) * 0.14));

/** For row charts in an export of fixed height: how many of `n` rows fit in what `other` leaves, and how tall each may grow. On a page: all rows, as designed. */
export function fitRows(c: Chart, n: number, rowH: number, other: number, max: number): { n: number; rowH: number; note: string } {
  if (!c.fixed || !c.H) return { n, rowH, note: "" };
  const all = n * rowH <= c.H - other, room = c.H - other - (all ? 0 : 20), k = Math.max(1, Math.min(n, Math.floor(room / rowH)));
  return { n: k, rowH: Math.max(rowH, Math.min(max, room / k)), note: k < n ? `Showing ${k} of ${n}` : "" };
}

/* ---------- football facts the charts share ---------- */
export const STAT_GROUP: Record<string, string> = {
  gls_per90: "Finishing", xg_per90: "Finishing", sh_per90: "Finishing", sot_per90: "Finishing", box_per90: "Finishing",
  ast_per90: "Creating", xag_per90: "Creating", prgp_per90: "Creating", prgc_per90: "Creating", pass_per90: "Creating", final3_per90: "Creating", long_per90: "Creating", drb_per90: "Creating",
  press_per90: "Defending", rec_per90: "Defending",
  tkl_per90: "Defending", int_per90: "Defending", blk_per90: "Defending", clr_per90: "Defending", aer_won_per90: "Defending",
  saves_per90: "Shot-stopping", psxg_net_per90: "Shot-stopping",
};
export const GROUP_ORDER = ["Finishing", "Shot-stopping", "Creating", "Passing", "Defending"];
/** The group a stat belongs to; for keepers, progressive passes count as Passing. */
export const statGroup = (stat: string, pos?: string) => (pos === "GK" && STAT_GROUP[stat] === "Creating" ? "Passing" : STAT_GROUP[stat] ?? "Other");
/** Blue, orange, green: the same colour for a group whoever the player is. */
export const groupColor = (g: string, t: ChartTheme) => (g === "Finishing" || g === "Shot-stopping" ? t.series[0] : g === "Creating" || g === "Passing" ? t.series[1] : g === "Defending" ? t.series[2] : t.context);

/** Pitch slots in metres from the own goal line and the left touchline (attacking up). Rare slots fold into their neighbours. */
export const SLOT_ALIAS: Record<string, string> = { "Second Striker": "Centre-Forward", "Left Midfield": "Left Winger", "Right Midfield": "Right Winger" };
export const PITCH_SLOTS: Record<string, { along: number; across: number; short: string }> = {
  Goalkeeper: { along: 8, across: 34, short: "GK" }, "Centre-Back": { along: 24, across: 34, short: "CB" },
  "Left-Back": { along: 28, across: 10, short: "LB" }, "Right-Back": { along: 28, across: 58, short: "RB" },
  "Defensive Midfield": { along: 42, across: 34, short: "DM" }, "Central Midfield": { along: 60, across: 34, short: "CM" },
  "Attacking Midfield": { along: 78, across: 34, short: "AM" }, "Left Winger": { along: 78, across: 10, short: "LW" },
  "Right Winger": { along: 78, across: 58, short: "RW" }, "Centre-Forward": { along: 96, across: 34, short: "ST" },
};
/** Used when tm_sub_position is missing. */
export const POS_SLOT: Record<string, string> = {
  GK: "Goalkeeper", CB: "Centre-Back", FULLBACK: "Left-Back", CDM: "Defensive Midfield", CM: "Central Midfield", CAM: "Attacking Midfield",
  WINGER: "Left Winger", ST: "Centre-Forward",
};

/** Diverging fill for "SDs above target": orange below, grey on target, blue above. */
export function divergingFill(v: number, t: ChartTheme): { fill: string; ink: string } {
  const a = Math.abs(v), i = a < 0.25 ? 0 : a < 0.75 ? 1 : a < 1.5 ? 2 : 3;
  const fill = i === 0 ? t.neutral : v < 0 ? [t.overTint, "#E57A38", "#C25400"][i - 1] : [t.underTint, "#5F7BEE", "#2448E0"][i - 1];
  return { fill, ink: i === 3 ? "#FFFFFF" : DARK_TEXT };
}
export function percentileFill(v: number, t: ChartTheme): { fill: string; ink: string } {
  const fill = v < 40 ? t.neutral : v < 60 ? "#C9D3FB" : v < 80 ? "#8FA4F5" : v < 95 ? "#5F7BEE" : "#2448E0";
  return { fill, ink: v >= 95 ? "#FFFFFF" : DARK_TEXT };
}
export const ordinal = (n: number) => {
  const r = Math.round(n), t = r % 100;
  return `${r}${t > 10 && t < 14 ? "th" : ["th", "st", "nd", "rd"][r % 10] ?? "th"}`;
};
