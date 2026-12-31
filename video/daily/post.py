"""Posts the day's finished videos through Buffer and keeps the log the story finder learns from.

    python -m video.daily.post results --log log.json                     how earlier videos did
    python -m video.daily.post send --day day.json --videos dir --log log.json [--draft]

Instagram gets two a day, videos made by hand included. TikTok and YouTube get only the best one: Buffer's free plan takes one YouTube video in 24 hours.
Nothing here signs in to a social network. Needs BUFFER_API_KEY (publish.buffer.com/settings/api).
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import time
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

from video.daily.find import LINK, PER_DAY, SEASON_FORMATS, room

ORG = "6b2dcc5dfeec6074dabd4824"
CHANNELS = {"instagram": "6b2dccd401be4a856cea8492", "tiktok": "6b2dccfe01be4a856cea85b6", "youtube": "6b2dcced01be4a856cea8543"}
NY = ZoneInfo("America/New_York")
SLOTS = ["11:30", "17:30"]
SOON, LAST = timedelta(minutes=20), "23:00"           # Buffer needs time to prepare a video; nothing goes out later than this
YT_GAP = timedelta(hours=24, minutes=10)
COVER = {"towers": 2600, "settle": 1100, "ranking": 800, "twin": 1600, "guess": 1200, "higher": 800, "erase": 1500, "shots": 1500, "lie": 900, "missing": 800, "blame": 4700, "rest": 1500}      # the frame with the headline on it


class Buffer:
    def __init__(self):
        self.http = requests.Session()
        self.http.headers["Authorization"] = f"Bearer {os.environ['BUFFER_API_KEY']}"

    def ask(self, query: str, **variables) -> dict:
        r = self.http.post("https://api.buffer.com", json={"query": query, "variables": variables}, timeout=60)
        body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code != 200 or body.get("errors"):
            raise RuntimeError(f"Buffer said {r.status_code}: {json.dumps(body.get('errors') or r.text[:300])}")
        return body["data"]

    def upload(self, path: Path) -> str:
        b64 = lambda s: base64.b64encode(s.encode()).decode()
        data = path.read_bytes()
        r = self.http.post("https://uploads.buffer.com/uploads", data=data, timeout=600, headers={
            "Tus-Resumable": "1.0.0", "Content-Type": "application/offset+octet-stream", "Upload-Length": str(len(data)),
            "Upload-Metadata": f"filename {b64(path.name)},organizationId {b64(ORG)}"})
        if r.status_code != 201:
            raise RuntimeError(f"upload refused, {r.status_code}: {r.text[:300]}")
        body = r.json()
        asset, wait = (body.get("asset") or body)["id"], 5
        for _ in range(12):
            time.sleep(wait)
            wait = min(wait * 2, 60)
            edges = self.ask("query($i: AssetsInput!) { assets(input: $i) { edges { node { id status } } } }", i={"organizationId": ORG, "ids": [asset]})["assets"]["edges"]
            state = next((e["node"]["status"] for e in edges if e["node"]["id"] == asset), "processing")
            if state == "ready":
                return asset
            if state == "failed":
                raise RuntimeError("Buffer could not read the video")
        raise RuntimeError("Buffer never finished preparing the video")

    def post(self, where: str, asset: str, video: dict, at: datetime, draft: bool) -> str:
        text = caption(video, where)
        meta = {"instagram": {"type": "reel", "shouldShareToFeed": True, "isAiGenerated": True},
                "tiktok": {"isAiGenerated": True, "isBrandOrganic": True},
                "youtube": {"type": "short", "title": yt_title(video["title"]), "categoryId": "17", "privacy": "public", "madeForKids": False, "isAiGenerated": True}}[where]
        got = self.ask("mutation($i: CreatePostInput!) { createPost(input: $i) { ... on PostActionSuccess { post { id } } ... on MutationError { message } } }", i={
            "channelId": CHANNELS[where], "schedulingType": "automatic", "mode": "customScheduled", "dueAt": at.astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
            "text": text, "metadata": {where: meta}, "assets": [{"video": {"id": asset, "metadata": {"thumbnailOffset": COVER[video["format"]]}}}], **({"saveToDraft": True} if draft else {})})["createPost"]
        if "post" not in got:
            raise RuntimeError(f"{where}: {got.get('message')}")
        return got["post"]["id"]

    def metrics(self) -> dict[str, dict]:
        """Post id -> {status, link, views} for our latest posts."""
        out, after = {}, None
        for _ in range(4):
            page = self.ask("query($i: PostsInput!, $after: String) { posts(first: 100, after: $after, input: $i) { edges { node { id status externalLink metrics { type name value } } } pageInfo { hasNextPage endCursor } } }",
                            i={"organizationId": ORG, "filter": {"channelIds": list(CHANNELS.values()), "status": ["sent", "error"]}, "sort": [{"field": "dueAt", "direction": "desc"}]}, after=after)["posts"]
            for e in page["edges"]:
                n = e["node"]
                views = [m["value"] for m in n.get("metrics") or [] if re.search(r"view|play", f"{m['type']} {m['name']}", re.I)]
                out[n["id"]] = {"status": n["status"], "link": n.get("externalLink"), "views": max(views) if views else None}
            if not page["pageInfo"]["hasNextPage"]:
                break
            after = page["pageInfo"]["endCursor"]
        return out


def tag(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode())


def yt_title(s: str) -> str:
    return s if len(s) < 60 else s[:57].rsplit(" ", 1)[0] + "..."


def caption(video: dict, where: str) -> str:
    tags = list(dict.fromkeys(t for t in map(tag, video["tags"]) if t))[:3] + ["football", "soccer"]
    parts = [video["post"]]
    if video["format"] in SEASON_FORMATS:
        d = date.fromisoformat(video["day"]) - timedelta(days=1)
        parts.append(f"League numbers up to {d.day} {d:%B}.")
    parts.append(f"StatTrick is live: https://{LINK}" if where == "youtube" else f"StatTrick is live at {LINK}")
    parts.append(" ".join(f"#{t}" for t in dict.fromkeys(tags + (["shorts"] if where == "youtube" else []))))
    return "\n\n".join(parts)


def times(day: date, now: datetime, n: int) -> list[datetime]:
    """Today's posting times. When the data came late, what is left is spread over the rest of the day."""
    clock = lambda s: datetime.combine(day, datetime.strptime(s, "%H:%M").time(), NY)
    slots, first, last = [clock(s) for s in SLOTS][:n], now + SOON, clock(LAST)
    if n and slots[0] >= first:
        return slots
    if first >= last:
        return []
    ahead = [s for s in slots if s >= first]
    if len(ahead) == n:
        return ahead
    step = min(max((last - first) / max(n - 1, 1), timedelta(minutes=90)), timedelta(hours=6))
    return [t for t in (first + step * i for i in range(n)) if t <= last]


def yt_time(day: date, now: datetime, log: list[dict]) -> datetime | None:
    """11:30, or a day after the last one. A day is skipped rather than posted too close, because Buffer fails it."""
    sent = [datetime.fromisoformat(e["at"]["youtube"]) for e in log if "youtube" in e.get("at", {})]
    at = max(times(day, now, 1) + ([max(sent) + YT_GAP] if sent else []), default=None)
    return at if at and at.astimezone(NY).date() == day else None


def tiktok_free(at: datetime, log: list[dict]) -> bool:
    """TikTok gets one video a day, the best one, until its views are back (Sujal, 29 Dec 2026). A video scheduled by hand counts too."""
    return all(datetime.fromisoformat(e["at"]["tiktok"]).astimezone(NY).date() != at.astimezone(NY).date() for e in log if "tiktok" in e.get("at", {}))


def send(a) -> None:
    day, log = json.loads(Path(a.day).read_text()), json.loads(Path(a.log).read_text()) if Path(a.log).exists() else []
    d, now, buffer = date.fromisoformat(day["day"]), datetime.now(NY), Buffer()
    left = room(log, d)                                                   # again, because one may have been scheduled by hand while these were filmed
    ready = [v | {"day": day["day"], "file": f} for v in day["videos"] if (f := next(iter(Path(a.videos).rglob(f"{v['id']}.mp4")), None))][:left]
    best = ready[0]["id"] if ready else None
    ready.sort(key=lambda v: v["format"] not in SEASON_FORMATS)           # season numbers go out before the day's later games change them
    slots, yt, failed = times(d, now, PER_DAY - left + len(ready))[-len(ready):] if ready else [], yt_time(d, now, log), []
    for v, at in zip(ready, slots):
        entry = {k: v[k] for k in ("id", "day", "key", "format", "players", "title", "score", "why")} | {"posts": {}, "at": {}, "views": None}
        try:
            asset = buffer.upload(v["file"])
        except RuntimeError as e:
            failed.append(f"{v['title']}: {e}"); continue
        for where in CHANNELS:
            when = yt if where == "youtube" else at
            if where == "youtube" and (v["id"] != best or not yt):
                continue
            if where == "tiktok" and (v["id"] != best or not tiktok_free(at, log)):
                continue
            try:
                entry["posts"][where] = buffer.post(where, asset, v, when, a.draft); entry["at"][where] = when.isoformat(timespec="minutes")
            except RuntimeError as e:
                failed.append(f"{v['title']}: {e}")
        if entry["posts"] and not a.draft:
            log.append(entry)
        print(entry["title"], entry["at"])
    if not a.draft:
        Path(a.log).write_text(json.dumps(log, ensure_ascii=False, indent=1))
    missing = [v["title"] for v in day["videos"][:left] if v["id"] not in {r["id"] for r in ready}]
    report = {"day": day["day"], "posted": [{"title": e["title"], "format": e["format"], "why": e["why"], "at": e["at"]} for e in log if e["day"] == day["day"]], "ideas": day["ideas"], "notes": day["notes"] + failed + [f"not finished: {m}" for m in missing]}
    Path(a.log).with_name("today.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
    print("\n".join(report["notes"]))
    if failed or left and not ready:
        sys.exit(1)


def results(a) -> None:
    path = Path(a.log)
    if not path.exists():
        return
    log, seen = json.loads(path.read_text()), Buffer().metrics()
    for e in log:
        got = {w: seen[i] for w, i in e["posts"].items() if i in seen}
        views = [g["views"] for w, g in got.items() if g["views"] is not None and w != "youtube"]     # YouTube only gets the best one, so counting it would flatter that format
        e["views"] = sum(views) if views else e["views"]
        e["links"] = {w: g["link"] for w, g in got.items() if g["link"]} or e.get("links", {})
        e["failed"] = [w for w, g in got.items() if g["status"] == "error"]
    path.write_text(json.dumps(log, ensure_ascii=False, indent=1))


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("do", choices=["results", "send"]); p.add_argument("--log", required=True); p.add_argument("--day"); p.add_argument("--videos"); p.add_argument("--draft", action="store_true")
    a = p.parse_args()
    {"results": results, "send": send}[a.do](a)


if __name__ == "__main__":
    main()
