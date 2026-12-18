#!/usr/bin/env python3
"""Fetch known ALPR (license-plate reader, e.g. Flock) camera locations from OpenStreetMap via the Overpass API.

Same crowdsourced data that DeFlock uses: nodes tagged surveillance:type=ALPR (also man_made=surveillance + surveillance:type=ALPR).
Area: all of Michigan + northern Ohio around Toledo/Monroe.

Writes alpr/alpr_mi.json:  {"v":1,"fields":["lat","lon","operator","brand","direction"],"generated":ISO,"source":..,"counts":{..},"cams":[[lat,lon,operator,brand,direction],...]}
Only those five fields are kept (no OSM ids, users or timestamps).

Behaviour: polite User-Agent, one request per endpoint (sequential, 1 s apart), cached (skips the network when the file is < MAX_AGE hours old
unless --force), and on ANY failure the last good file is kept untouched (exit 0 when a usable file still exists, 1 when there is none).
Usage: fetch_alpr.py [--force] [--out FILE]   env ALPR_ENDPOINTS=comma list (testing)
"""
import json, os, sys, time, math, urllib.request, urllib.parse, datetime, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "alpr_oh.json")
MAX_AGE_H = 6           # twice-daily routine (about 9 h apart) refetches each run, but never hammer Overpass more often than this
BUDGET_S = int(os.environ.get("ALPR_BUDGET", "100"))   # whole fetch gives up (keeping the last good file) after this many seconds
DEADLINE = time.time() + BUDGET_S
UA = "OhioDealsAlprFetch/1.0 (private hobby app; contact peonyreed96@mail.grokbot.com)"
# public Overpass instances, tried in order. (overpass-api.de refuses some cloud IPs, so it is last.)
ENDPOINTS = ["https://maps.mail.ru/osm/tools/overpass/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
             "https://overpass.private.coffee/api/interpreter", "https://overpass-api.de/api/interpreter"]
OH_BBOX = "41.15,-84.85,41.80,-82.40"   # northern Ohio: Toledo, Sandusky, Findlay, Fremont, Lorain-west
MIN_KEEP = 0.7          # a new result smaller than 70% of the last good file is treated as a failed/partial fetch

def query(kind):
    sel = '["surveillance:type"="ALPR"]'
    where = "(38.40,-84.82,41.98,-80.51)"   # Ohio bounding box (the state-area query times out on public mirrors)
    pre = ""
    return '[out:json][timeout:150];%s(node%s%s;);out body qt;' % (pre, sel, where)

def post(url, q, timeout=170):
    left = DEADLINE - time.time()
    if left < 8: raise TimeoutError("time budget used up")
    timeout = min(timeout, left)
    req = urllib.request.Request(url, data=urllib.parse.urlencode({"data": q}).encode(), headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = r.read()
    d = json.loads(body)
    if not isinstance(d, dict) or "elements" not in d: raise ValueError("no elements in reply")
    if "remark" in d and "error" in str(d["remark"]).lower() and not d["elements"]: raise ValueError(d["remark"][:80])
    return d

def post_retry(url, q, tries=3):
    """Overpass mirrors answer 502/504 under load; retry politely (5 s, 15 s) before giving up on an endpoint."""
    for i in range(tries):
        try: return post(url, q)
        except Exception as e:
            if i == tries - 1 or isinstance(e, TimeoutError) or DEADLINE - time.time() < 25: raise
            time.sleep(5 * (3 ** i))

def clean(t):
    t = (t or "").strip()
    return t[:60]

def cams_from(d):
    out = {}
    for e in d["elements"]:
        if e.get("type") != "node" or "lat" not in e: continue
        t = e.get("tags", {})
        if t.get("surveillance:type") != "ALPR": continue
        direction = t.get("camera:direction") or t.get("direction") or ""
        brand = t.get("brand") or t.get("manufacturer") or ""
        out[(round(e["lat"], 6), round(e["lon"], 6))] = [round(e["lat"], 6), round(e["lon"], 6), clean(t.get("operator")), clean(brand), clean(direction)]
    return list(out.values())

def haversine_mi(a, b, c, d):
    R = 3958.8; p1, p2 = math.radians(a), math.radians(c); dl = math.radians(d - b); dp = p2 - p1
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))

MONROE = (41.6528, -83.5379)   # Toledo (variable name kept)
def counts(cams):
    """MI = inside the Michigan area query is not stored per camera, so count by the lat/lon box + Monroe radius (120 min at 4 + 1.4 x straight-line miles)."""
    r120 = (120 - 4) / 1.4
    return {"total": len(cams), "within_120min_of_monroe": sum(1 for c in cams if haversine_mi(MONROE[0], MONROE[1], c[0], c[1]) <= r120)}

def load_good(path):
    try:
        d = json.load(open(path))
        if d.get("v") == 1 and isinstance(d.get("cams"), list) and len(d["cams"]) > 0: return d
    except Exception: pass
    return None

def main():
    force = "--force" in sys.argv
    out = OUT
    if "--out" in sys.argv: out = sys.argv[sys.argv.index("--out") + 1]
    good = load_good(out)
    if good and not force:
        age_h = (time.time() - os.path.getmtime(out)) / 3600
        if age_h < MAX_AGE_H:
            print("alpr: cache is %.1f h old, %d cameras (use --force to refetch)" % (age_h, len(good["cams"]))); return 0
    eps = [e for e in os.environ.get("ALPR_ENDPOINTS", "").split(",") if e] or ENDPOINTS
    cams = {}; src = None; mi_n = oh_n = 0; last_err = None
    for ep in eps:
        try:
            dm = post_retry(ep, query("mi")); time.sleep(1)
            do = post_retry(ep, query("oh"))
            mi = cams_from(dm); oh = cams_from(do)
            allc = {(c[0], c[1]): c for c in mi + oh}
            if good and len(allc) < MIN_KEEP * len(good["cams"]): raise ValueError("suspiciously small result (%d vs %d)" % (len(allc), len(good["cams"])))
            if len(allc) < 50: raise ValueError("too few cameras (%d)" % len(allc))
            cams = list(allc.values()); src = urllib.parse.urlparse(ep).netloc; mi_n, oh_n = len(mi), len(oh); break
        except Exception as e:
            last_err = "%s: %s" % (urllib.parse.urlparse(ep).netloc, type(e).__name__ + " " + str(e)[:100])
            print("alpr: endpoint failed - " + last_err, file=sys.stderr); time.sleep(1)
    if not cams:
        if good: print("alpr: all endpoints failed, keeping last good file (%d cameras)" % len(good["cams"])); return 0
        print("alpr: FAILED and no earlier file exists", file=sys.stderr); return 1
    cams.sort()
    doc = {"v": 1, "fields": ["lat", "lon", "operator", "brand", "direction"], "generated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "source": "OpenStreetMap contributors (ODbL), surveillance:type=ALPR, via Overpass " + src, "counts": dict(counts(cams), michigan=mi_n, ohio_bbox=oh_n), "cams": cams}
    tmp = out + ".tmp"
    with open(tmp, "w") as f: json.dump(doc, f, separators=(",", ":"), ensure_ascii=False)
    os.replace(tmp, out)
    print("alpr: %d cameras (Michigan %d, northern Ohio %d), %d within ~120 min of Monroe, via %s" % (len(cams), mi_n, oh_n, doc["counts"]["within_120min_of_monroe"], src))
    return 0

if __name__ == "__main__": sys.exit(main())
