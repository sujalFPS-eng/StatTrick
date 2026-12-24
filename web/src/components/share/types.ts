import { createContext, type ReactNode } from "react";

/** What the export asks a chart to draw. Pass it straight to the chart: <Butterfly {...data} {...p} />. */
export interface ShareRenderProps { width: number; height: number; fontScale: number; progress: number }

/** Everything the vertical export needs from a chart. Pages fill it in on ChartCard's `share` prop. */
export interface ShareSpec {
  /** The finding, used as the editable headline. State only what the data shows. */
  hook: string;
  /** Under the chart, e.g. "FBref, FotMob". */
  source: string;
  /** e.g. "Values: June 2026". */
  asOf?: string;
  /** In-app path that rebuilds this chart for "Copy link". Defaults to the current address. */
  path?: string;
  /** What the clip ends on, unless the visitor has set their own line. */
  endLine?: string;
  /** Without extension. */
  fileName?: string;
  /** The same chart at export size. The caller sets the theme with ChartThemeContext. */
  render: (p: ShareRenderProps) => ReactNode;
}

/** ShareStudio provides this from Layout. While it's null, no Share button is drawn. */
export const ShareContext = createContext<((spec: ShareSpec) => void) | null>(null);
