/** The 12-month price forecast is off: see FORECASTS_ON in src/common.py, and switch both together. */
export const FORECASTS_ON: boolean = false;

/** From this date FotMob works out prices with a different method: never read a rise or fall across it. */
export const NEW_PRICES = "2026-01-01";
export const PRICE_NOTE = "FotMob, one of our two price sources, changed how it works out prices in January 2026. A jump at that point is the new method, not a real rise or fall.";

/** Table columns without the forecast ones while it is off. */
export const live = (cols: string[]) => (FORECASTS_ON ? cols : cols.filter((c) => !c.startsWith("forecast_")));
