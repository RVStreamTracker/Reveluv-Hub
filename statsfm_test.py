import json, os, sys, urllib.request, urllib.parse, urllib.error

BASE = "https://api.stats.fm/api/v1"
USER = (os.environ.get("SFM_USER") or "").strip()

def get(path):
    url = BASE + path
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (RVStreamTracker test)", "Origin": "https://rvstreamtracker.github.io", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            body = r.read().decode("utf-8", "replace")
            cors = r.headers.get("access-control-allow-origin")
            return r.status, cors, body
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("access-control-allow-origin"), e.read().decode("utf-8", "replace")
    except Exception as e:
        return None, None, str(e)

def show(title, path):
    code, cors, body = get(path)
    print("\n=== " + title + "\n" + path + "\nstatus: " + str(code) + " | CORS allow-origin: " + str(cors))
    print(body[:700].replace("\n", " "))
    try: return json.loads(body)
    except Exception: return None

if not USER:
    sys.exit("Type a stats.fm username when you run this.")

u = show("1. find the profile", "/users/" + urllib.parse.quote(USER))
uid = ((u or {}).get("item") or {}).get("id") or USER
show("2. lifetime totals", "/users/" + uid + "/streams/stats?range=lifetime")
show("3. top tracks, lifetime", "/users/" + uid + "/top/tracks?range=lifetime&limit=5")
show("4. top tracks, 4 weeks", "/users/" + uid + "/top/tracks?range=weeks&limit=5")
s = show("5. search for Red Velvet", "/search/elastic?query=Red%20Velvet&type=artist&limit=3")
aid = None
try: aid = s["items"]["artists"][0]["id"]
except Exception: pass
if aid:
    show("6. my streams of that artist", "/users/" + uid + "/streams/artists/" + str(aid) + "/stats?range=lifetime")
# find Red Velvet songs this person actually played, then ask for per-song counts
rv = []
code, cors, body = get("/users/" + uid + "/top/tracks?range=lifetime&limit=500")
try:
    for it in json.loads(body)["items"]:
        tr = it["track"]
        if any(a["id"] == 81729 for a in tr["artists"]):
            rv.append((tr["id"], tr["name"], it.get("streams"), it.get("position")))
except Exception as e:
    print("\ncould not read top tracks:", e)
print("\n=== 7. Red Velvet songs found in the lifetime top list: " + str(len(rv)))
for r in rv[:8]: print("   id", r[0], "|", r[1], "| streams in list:", r[2], "| position:", r[3])
for r in rv[:3]:
    show("8. per-song lifetime count for " + r[1], "/users/" + uid + "/streams/tracks/" + str(r[0]) + "/stats?range=lifetime")
show("9. artist top songs (try A)", "/users/" + uid + "/top/artists/81729/tracks?range=lifetime&limit=5")
show("10. artist top songs (try B)", "/users/" + uid + "/top/tracks?range=lifetime&limit=5&artistId=81729")
show("11. search by song name", "/search/elastic?query=Psycho&type=track&limit=5")
print("\nisPlus for this profile:", ((u or {}).get("item") or {}).get("isPlus"))
