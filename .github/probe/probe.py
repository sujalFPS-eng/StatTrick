"""Temporary diagnostic: one GET per source to see why the weekly scraper fails."""
import re, requests
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
      "Accept-Language": "en-US,en;q=0.9"}
s = requests.Session()
def show(name, r, n=400):
    print(f"\n### {name}: {r.status_code} {r.headers.get('content-type')} len={len(r.content)} server={r.headers.get('server')} cf={r.headers.get('cf-ray')}")
    t = re.search(r"<title>(.*?)</title>", r.text, re.S)
    print("title:", t.group(1).strip()[:120] if t else None)
    print(r.text[:n].replace("\n", " "))
def tryget(name, url, n=400, **kw):
    try:
        r = s.get(url, headers={**UA, **kw.pop("headers", {})}, timeout=40, **kw); show(name, r, n); return r
    except Exception as e:
        print(f"\n### {name}: EXC {e}")
r = tryget("understat league page", "https://understat.com/league/EPL/2026", 300)
if r is not None and r.ok:
    h = r.text
    print("has playersData:", "playersData" in h, "| JSON.parse count:", h.count("JSON.parse"))
    print("scripts:", re.findall(r'<script[^>]+src="([^"]+)"', h))
    print("vars:", re.findall(r"var\s+(\w+)\s*=", h)[:30])
    for src in re.findall(r'<script[^>]+src="([^"]+)"', h):
        if "understat" in src or src.startswith("/"):
            u = src if src.startswith("http") else "https://understat.com" + src
            js = s.get(u, headers=UA, timeout=40).text
            for m in re.finditer(r"(getLeagueData|getPlayersStats|getPlayerData|fetch\(|\$\.ajax|\.post\(|\.get\()", js):
                print("   JS", u[-40:], "...", js[max(0, m.start()-150): m.end()+250].replace("\n", " "))
r = tryget("understat getLeagueData", "https://understat.com/getLeagueData/EPL/2026", 1500,
       headers={"X-Requested-With": "XMLHttpRequest", "Referer": "https://understat.com/league/EPL/2026"})
r = tryget("TM squad", "https://www.transfermarkt.com/fc-arsenal/kader/verein/11/saison_id/2026/plus/1", 200)
if r is not None and r.ok: print("TM has rows:", r.text.count('class="odd"') + r.text.count('class="even"'))
tryget("fbref plain", "https://fbref.com/en/comps/Big5/stats/players/Big-5-European-Leagues-Stats", 150)
r = tryget("fotmob UCL league", "https://www.fotmob.com/api/leagues?id=42", 300)
r = tryget("fotmob EPL league page", "https://www.fotmob.com/leagues/47/stats/premier-league", 200)
if r is not None and r.ok:
    print("fotmob stat urls:", sorted(set(re.findall(r'https://data\.fotmob\.com/stats/[^"\\]+', r.text)))[:20])
tryget("espn UCL scoreboard", "https://site.api.espn.com/apis/site/v2/sports/soccer/uefa.champions/scoreboard?dates=20261209", 300)
