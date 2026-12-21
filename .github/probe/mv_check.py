"""Temporary: do FotMob player pages carry a market value? Uses ids from the fresh fotmob file."""
import re, sys, time, requests, pandas as pd
sys.path.insert(0, ".")
df = pd.read_csv("data/fotmob_2627.csv").sort_values("time", ascending=False)
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"}
for _, r in df.head(3).iterrows():
    h = requests.get(f"https://www.fotmob.com/players/{int(r.fotmob_id)}/x", headers=UA, timeout=40).text
    print("\n###", r.player_name, r.team_title, len(h))
    for kw in ["marketValue", "transferValue", "Market value", "contractEnd", "birthDate"]:
        i = h.find(kw); print(" ", kw, i, h[max(0, i-80):i+220].replace("\n", " ") if i >= 0 else "")
    time.sleep(2)
