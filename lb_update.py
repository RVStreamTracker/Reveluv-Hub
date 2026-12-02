import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import update  # update.py song list

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SERVICE_KEY = os.environ.get("SUPABASE_SERVICE_KEY", "").strip()
LASTFM_KEY = os.environ.get("LASTFM_KEY", "").strip()
LASTFM = "https://ws.audioscrobbler.com/2.0/"
SFM = "https://api.stats.fm/api/v1"
SFM_FAMILY = {"red velvet", "irene", "seulgi", "wendy", "joy", "yeri", "irene seulgi", "red velvet irene seulgi"}
LASTFM_BLOCKED = False   # becomes True if Last.fm says the key owner needs Pro


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def titles():
    """Same song list the website uses, as normalised titles."""
    out = set()
    for t in list(update.SPOTIFY) + list(update.BSIDES) + list(update.JAPANESE):
        out.add(norm(t))
    for info in update.EXTRA.values():
        for t in info["songs"]:
            out.add(norm(t))
    out.discard("")
    return out


def sfm_get(path):
    for attempt in range(5):
        try:
            return http(SFM + path, {"User-Agent": "RVStreamTracker leaderboard", "Accept": "application/json"})
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(2 * (attempt + 1))
                continue
            print("  stats.fm error", e.code, "for", path[:60])
            return None
        except Exception as e:
            print("  stats.fm request failed:", e)
            time.sleep(1)
    return None


def statsfm_totals(uid, want):
    """Returns (week, month, alltime) of tracked-song plays, or None if the profile can't be read."""
    d = sfm_get("/users/" + uid + "/top/tracks?range=lifetime&limit=1000") or sfm_get("/users/" + uid + "/top/tracks?range=lifetime&limit=500")
    if not d or "items" not in d:
        return None
    found, arts = [], set()
    for it in d["items"]:
        tr = it.get("track") or {}
        artists = tr.get("artists") or []
        if not any(norm(a.get("name")) in SFM_FAMILY for a in artists) or norm(tr.get("name")) not in want:
            continue
        found.append(tr["id"])
        arts.update(a["id"] for a in artists if norm(a.get("name")) in SFM_FAMILY)
    alltime = 0
    for tid in found:
        r = sfm_get("/users/" + uid + "/streams/tracks/" + str(tid) + "/stats?range=lifetime")
        if r is None:
            return None
        alltime += int(((r.get("items") or {}).get("count")) or 0)
        time.sleep(0.15)
    now = int(time.time() * 1000)
    out = []
    for days in (7, 30):
        n = 0
        for a in arts:
            r = sfm_get("/users/" + uid + "/streams/artists/" + str(a) + "/stats?after=" + str(now - days * 86400000) + "&before=" + str(now))
            if r is None:
                return None
            n += int(((r.get("items") or {}).get("count")) or 0)
            time.sleep(0.15)
        out.append(n)
    return out[0], out[1], alltime


def track_keys():
    """Same matching the website uses: 'artist|title' in lowercase."""
    keys = set()
    for t in list(update.SPOTIFY) + list(update.BSIDES) + list(update.JAPANESE):
        keys.add(("Red Velvet|" + t).lower())
    for who, info in update.EXTRA.items():
        artist = "Red Velvet - IRENE & SEULGI" if who == "Irene & Seulgi" else who
        for t in info["songs"]:
            keys.add((artist + "|" + t).lower())
    return keys


def http(url, headers=None, data=None, method="GET"):
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    with urllib.request.urlopen(req, timeout=40) as r:
        body = r.read()
    return json.loads(body) if body else None


def sb(path, method="GET", payload=None):
    h = {"apikey": SERVICE_KEY, "Authorization": "Bearer " + SERVICE_KEY, "Content-Type": "application/json"}
    data = json.dumps(payload).encode() if payload is not None else None
    return http(SUPABASE_URL + "/rest/v1/" + path, h, data, method)


def lastfm_total(user, period, keys, max_pages):
    """Returns the number of tracked-song plays, or None if the profile can't be read."""
    total, page = 0, 1
    while True:
        q = urllib.parse.urlencode({"method": "user.getTopTracks", "user": user, "period": period,
                                    "limit": 1000, "page": page, "api_key": LASTFM_KEY, "format": "json"})
        d = None
        for attempt in range(4):
            try:
                d = http(LASTFM + "?" + q)
            except Exception as e:
                print("  request failed:", e)
                d = None
            if d and d.get("error") == 29:        # rate limited: wait and retry
                time.sleep(1.5 * (attempt + 1))
                continue
            break
        if not d or d.get("error") or "toptracks" not in d:
            if d and d.get("error"):
                print("  Last.fm error", d.get("error"), d.get("message"))
                if "pro" in str(d.get("message", "")).lower():
                    global LASTFM_BLOCKED
                    LASTFM_BLOCKED = True
            return None
        tt = d["toptracks"]
        tracks = tt.get("track") or []
        if isinstance(tracks, dict):
            tracks = [tracks]
        for t in tracks:
            a = t.get("artist") or {}
            artist = a.get("name") or a.get("#text") or ""
            if (artist + "|" + t.get("name", "")).lower() in keys:
                total += int(t.get("playcount") or 0)
        pages = int((tt.get("@attr") or {}).get("totalPages") or 1)
        if page >= pages or page >= max_pages:
            return total
        page += 1
        time.sleep(0.25)


def main():
    if not (SUPABASE_URL and SERVICE_KEY):
        print("Missing SUPABASE_URL or SUPABASE_SERVICE_KEY secret. Nothing to do.")
        sys.exit(1)
    keys = track_keys()
    want = titles()
    rows = sb("profiles?select=id,listen_source&show_on_leaderboard=eq.true") or []
    source = {r["id"]: r.get("listen_source") for r in rows}
    now = lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    # stats.fm listeners
    sf = [r for r in sb("statsfm_links?select=id,statsfm_id") or [] if source.get(r["id"]) == "statsfm"]
    print(len(sf), "stats.fm listener(s) on the leaderboard")
    ok = skipped = 0
    for n, r in enumerate(sf, 1):
        res = statsfm_totals(r["statsfm_id"], want)
        if res is None:
            print("Skipped stats.fm listener", n, "(could not read their stats.fm; keeping their old numbers)")
            skipped += 1
            continue
        week, month, alltime = res
        sb("profiles?id=eq." + r["id"], "PATCH", {
            "plays_week": week, "plays_month": month, "plays_all": alltime,
            "sfm_week": week, "sfm_month": month, "sfm_all": alltime, "sfm_at": now(), "scores_at": now()})
        print("Updated stats.fm listener", n, "- week", week, "month", month, "all", alltime)
        ok += 1

    # Last.fm listeners
    links = [r for r in sb("lastfm_links?select=id,lastfm_username") or [] if r["id"] in source and source[r["id"]] != "statsfm"]
    print(len(links), "Last.fm listener(s) on the leaderboard")
    for n, r in enumerate(links, 1):
        if not LASTFM_KEY:
            print("No LASTFM_KEY secret, skipping Last.fm listeners.")
            break
        if LASTFM_BLOCKED:
            print("Last.fm wants the key owner to have Pro, so skipping the other Last.fm listeners (their old numbers stay).")
            skipped += len(links) - n + 1
            break
        name = r["lastfm_username"]
        week = lastfm_total(name, "7day", keys, 6)
        month = lastfm_total(name, "1month", keys, 6) if week is not None else None
        alltime = lastfm_total(name, "overall", keys, 10) if month is not None else None
        if alltime is None:
            print("Skipped listener", n, "(could not read their Last.fm; keeping their old numbers)")
            skipped += 1
            continue
        sb("profiles?id=eq." + r["id"], "PATCH", {
            "plays_week": week, "plays_month": month, "plays_all": alltime,
            "lf_week": week, "lf_month": month, "lf_all": alltime, "scores_at": now()})
        print("Updated listener", n, "- week", week, "month", month, "all", alltime)
        ok += 1
    print("Done:", ok, "updated,", skipped, "skipped")


if __name__ == "__main__":
    main()
