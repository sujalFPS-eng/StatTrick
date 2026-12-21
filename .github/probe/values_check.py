"""Temporary: parse 40 FotMob player pages (8 per league) and compare with the last Transfermarkt values."""
import sys, time, requests, pandas as pd
sys.path.insert(0, ".")
from src import ingest_fotmob_values as fv
from src.common import name_key
df = pd.read_csv("data/fotmob_2627.csv")
pick = (df[df.time >= 300].sort_values("time", ascending=False).groupby("league").head(8))
tm = pd.read_csv("data/players.csv", low_memory=False)
tm = tm[tm.last_season >= 2024].assign(k=lambda x: x["name"].map(name_key)).drop_duplicates("k").set_index("k")
rows = []
with requests.Session() as s:
    for _, p in pick.iterrows():
        r = s.get(f"{fv.SITE}/players/{int(p.fotmob_id)}/x", headers=fv.HEADERS, timeout=40)
        parsed = fv.parse_player_page(r.text) if r.status_code == 200 else None
        time.sleep(1)
        if parsed is None:
            rows.append({"stats_name": p.player_name, "status": r.status_code, "parsed": False}); continue
        row, hist = parsed
        k = name_key(row["name"] or "")
        rows.append({"stats_name": p.player_name, "page_name": row["name"], "club": row["current_club_name"],
                     "value_m": round((row["market_value_in_eur"] or 0) / 1e6, 1),
                     "band": f"{(row['value_low'] or 0)/1e6:.1f}-{(row['value_high'] or 0)/1e6:.1f}",
                     "value_date": row["value_date"], "dob": row["date_of_birth"],
                     "contract": row["contract_expiration_date"], "pos": row["sub_position"],
                     "hist_pts": len(hist), "tm_june_m": round(tm["market_value_in_eur"].get(k, float("nan")) / 1e6, 1)})
out = pd.DataFrame(rows)
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 20); pd.set_option("display.max_rows", 60)
print(out.to_string())
ok = out.get("value_m", pd.Series(dtype=float)).gt(0)
print(f"\nparsed {out.get('page_name').notna().sum()}/{len(out)}, valued {ok.sum()}, "
      f"dob {out.get('dob').notna().sum()}, contract {out.get('contract').notna().sum()}, pos {out.get('pos').notna().sum()}")
both = out.dropna(subset=["tm_june_m"]); both = both[both.value_m > 0]
if len(both):
    import numpy as np
    print(f"vs Transfermarkt (June) on {len(both)} players: median ratio FotMob/TM "
          f"{np.median(both.value_m / both.tm_june_m):.2f}, rank corr {both.value_m.corr(both.tm_june_m, method='spearman'):.2f}")
