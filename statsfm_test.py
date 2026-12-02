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
t = show("7. search for the song Psycho", "/search/elastic?query=Red%20Velvet%20Psycho&type=track&limit=3")
tid = None
try: tid = t["items"]["tracks"][0]["id"]
except Exception: pass
if tid:
    show("8. my streams of that song", "/users/" + uid + "/streams/tracks/" + str(tid) + "/stats?range=lifetime")
    show("9. same, last 4 weeks", "/users/" + uid + "/streams/tracks/" + str(tid) + "/stats?range=weeks")
print("\nisPlus for this profile:", ((u or {}).get("item") or {}).get("isPlus"))
