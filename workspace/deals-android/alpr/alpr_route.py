#!/usr/bin/env python3
"""ALPR (license-plate-reader camera) route scoring and Google Maps waypoint picking.

Python mirror of /workspace/deals-android/web/alpr.js (same constants, same algorithm), so the Telegram bot can reuse it.
Pure stdlib. Routes are lists of (lon, lat) like OSRM GeoJSON; cameras are [lat, lon, operator, brand, direction] (alpr_mi.json "cams").
See alpr/README.md for the API summary.
"""
import json, math, os, time, urllib.request, urllib.parse

R_CAM_M = 50        # camera counts when within this many metres of the route line
DIV_M = 100         # avoid-route point is "off the fastest route" beyond this
CELL = 0.01
M_LAT = 110574.0
OSRM = "https://router.project-osrm.org/route/v1/driving/"
UA = "MIDealsAlprRoute/1.0 (private hobby app)"

def m_lon(lat): return 111320.0 * math.cos(math.radians(lat))

def hav(la1, lo1, la2, lo2):
    r = math.pi / 180; a = math.sin((la2 - la1) * r / 2) ** 2 + math.cos(la1 * r) * math.cos(la2 * r) * math.sin((lo2 - lo1) * r / 2) ** 2
    return 12742000 * math.asin(math.sqrt(a))

def dist_seg(plat, plon, alat, alon, blat, blon):
    """metres from point p to segment a-b (local flat projection)"""
    k = m_lon(plat); px = (plon - alon) * k; py = (plat - alat) * M_LAT; bx = (blon - alon) * k; by = (blat - alat) * M_LAT
    L2 = bx * bx + by * by; t = (px * bx + py * by) / L2 if L2 > 0 else 0.0; t = max(0.0, min(1.0, t))
    return math.hypot(px - t * bx, py - t * by)

class CamIndex:
    """Grid index over the camera list. CamIndex(cams) or CamIndex.from_file('alpr_mi.json')."""
    def __init__(self, cams):
        self.cams = cams; self.grid = {}
        for i, c in enumerate(cams): self.grid.setdefault((math.floor(c[0] / CELL), math.floor(c[1] / CELL)), []).append(i)

    @classmethod
    def from_file(cls, path=None):
        path = path or os.path.join(os.path.dirname(os.path.abspath(__file__)), "alpr_mi.json")
        return cls(json.load(open(path))["cams"])

    def near(self, coords, r=R_CAM_M):
        """sorted indices of cameras within r metres of the polyline coords [(lon, lat), ...]"""
        hit = set(); pad_la = r / 100000 * 1.2; pad_lo = r / 100000 * 2
        for i in range(len(coords) - 1):
            a, b = coords[i], coords[i + 1]
            la0 = min(a[1], b[1]) - pad_la; la1 = max(a[1], b[1]) + pad_la; lo0 = min(a[0], b[0]) - pad_lo; lo1 = max(a[0], b[0]) + pad_lo
            for ci in range(math.floor(la0 / CELL), math.floor(la1 / CELL) + 1):
                for cj in range(math.floor(lo0 / CELL), math.floor(lo1 / CELL) + 1):
                    for idx in self.grid.get((ci, cj), ()):
                        if idx in hit: continue
                        c = self.cams[idx]
                        if dist_seg(c[0], c[1], a[1], a[0], b[1], b[0]) <= r: hit.add(idx)
        return sorted(hit)

def _cum(coords):
    c = [0.0]
    for i in range(1, len(coords)): c.append(c[-1] + hav(coords[i - 1][1], coords[i - 1][0], coords[i][1], coords[i][0]))
    return c

class _Poly:
    def __init__(self, coords):
        self.coords = coords; self.cell = 0.003; self.m = {}
        for i in range(len(coords) - 1):
            a, b = coords[i], coords[i + 1]
            for ci in range(math.floor(min(a[1], b[1]) / self.cell), math.floor(max(a[1], b[1]) / self.cell) + 1):
                for cj in range(math.floor(min(a[0], b[0]) / self.cell), math.floor(max(a[0], b[0]) / self.cell) + 1):
                    self.m.setdefault((ci, cj), []).append(i)
    def dist(self, lon, lat):
        ci = math.floor(lat / self.cell); cj = math.floor(lon / self.cell); best = math.inf
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                for i in self.m.get((ci + di, cj + dj), ()):
                    a, b = self.coords[i], self.coords[i + 1]; d = dist_seg(lat, lon, a[1], a[0], b[1], b[0])
                    if d < best: best = d
        return best

def divergence_runs(avoid, fast, thr=DIV_M):
    """stretches of the avoid route that are farther than thr metres from the fastest route -> ([{i0, i1, len, d0}], cumulative metres)"""
    ix = _Poly(fast); c = _cum(avoid); runs = []; s = -1
    for i in range(len(avoid) + 1):
        far = i < len(avoid) and ix.dist(avoid[i][0], avoid[i][1]) > thr
        if far and s < 0: s = i
        if not far and s >= 0:
            e = i - 1; ln = c[e] - c[s]
            if ln >= 100: runs.append({"i0": s, "i1": e, "len": ln, "d0": c[s]})
            s = -1
    return runs, c

def pick_waypoints(avoid, fast, max_n=4):
    """up to max_n (lat, lon) via-points on the avoid route, inside each stretch where it leaves the fastest route (last one near the stretch's end)"""
    runs, c = divergence_runs(avoid, fast)
    if not runs: return []
    def mk(k):
        out = []
        for ri, r in enumerate(runs):
            n = max(1, min(k, math.ceil(r["len"] / 3000)))
            for j in range(1, n + 1): out.append((r["d0"] + r["len"] * (j - 0.15) / n, ri))
        return out
    w = mk(3)
    if len(w) > max_n: w = mk(1)
    if len(w) > max_n:
        order = sorted(range(len(runs)), key=lambda i: (-runs[i]["len"], runs[i]["d0"]))[:max_n]; keep = set(order); w = [x for x in w if x[1] in keep]
    out = []
    for at, _ in sorted(w):
        i = 0
        while i < len(c) - 1 and c[i] < at: i += 1
        out.append((avoid[i][1], avoid[i][0]))
    return out

def detour_vias(fast, cam_idx, index, max_clusters=2):
    """candidate detour via-points (lat, lon): perpendicular offsets to both sides of the biggest camera clusters on the fastest route"""
    if not cam_idx or len(fast) < 2: return []
    c = _cum(fast); total = c[-1]; pos = []
    for idx in cam_idx:
        cm = index.cams[idx]; bi = 0; bd = math.inf
        for i, p in enumerate(fast):
            d = abs(p[1] - cm[0]) + abs(p[0] - cm[1])
            if d < bd: bd = d; bi = i
        pos.append(bi)
    pos.sort(); cl = []
    for p in pos:
        if cl and c[p] - c[cl[-1]["last"]] < 1500: cl[-1]["last"] = p; cl[-1]["n"] += 1
        else: cl.append({"first": p, "last": p, "n": 1})
    cl.sort(key=lambda k: (-k["n"], k["first"]))
    d = max(500.0, min(2500.0, 0.05 * total)); out = []
    for k in sorted(cl[:max_clusters], key=lambda k: k["first"]):
        m = round((k["first"] + k["last"]) / 2); a = fast[max(0, m - 5)]; b = fast[min(len(fast) - 1, m + 5)]; p = fast[m]
        kk = m_lon(p[1]); dx = (b[0] - a[0]) * kk; dy = (b[1] - a[1]) * M_LAT; L = math.hypot(dx, dy) or 1.0; dx /= L; dy /= L
        for s in (1, -1): out.append((p[1] + s * (dx * d) / M_LAT, p[0] + s * (-dy * d) / kk))
    return out

def cap_minutes(fast_min):
    """extra minutes accepted for fewer cameras: 35% of the trip, at least 4 and at most 15"""
    return max(4.0, min(15.0, 0.35 * fast_min))

def choose(fast, cands):
    """fewest cameras within the time cap (ties: quickest). Routes are dicts with 'min' and 'n'."""
    best = fast
    for c in cands:
        if c["min"] - fast["min"] > cap_minutes(fast["min"]) + 1e-9: continue
        if c["n"] < best["n"] or (c["n"] == best["n"] and c["min"] < best["min"]): best = c
    return best

TRIP_CAP_MIN = 30
def trim_trip(legs, cap_min=TRIP_CAP_MIN):
    """whole-trip time cap: revert the legs that save the fewest cameras per extra minute until total extra time <= cap_min (mutates legs' 'chosen'/'vias')"""
    extra = lambda: sum(l["chosen"]["min"] - l["fast"]["min"] for l in legs)
    while extra() > cap_min + 1e-9:
        w, wv = -1, math.inf
        for k, l in enumerate(legs):
            dm = l["chosen"]["min"] - l["fast"]["min"]
            if l["chosen"] is l["fast"] or dm <= 0: continue
            v = (l["fast"]["n"] - l["chosen"]["n"]) / dm
            if v < wv: wv, w = v, k
        if w < 0: break
        legs[w]["chosen"] = legs[w]["fast"]; legs[w]["vias"] = []; legs[w]["extra_min"] = 0.0

def chunk_points(pts, max_wp=9):
    """split an ordered point list into Google Maps links of at most max_wp waypoints each (consecutive links share their end/start point)"""
    step = max_wp + 1; return [pts[i:min(len(pts), i + step + 1)] for i in range(0, len(pts) - 1, step)]

def maps_urls(points, max_wp=9):
    """points: ordered list of 'lat,lon' or address strings (origin first, destination last) -> list of Google Maps directions URLs"""
    urls = []
    for seg in chunk_points(points, max_wp):
        u = "https://www.google.com/maps/dir/?api=1&origin=%s&destination=%s&travelmode=driving" % (urllib.parse.quote(seg[0], safe=""), urllib.parse.quote(seg[-1], safe=""))
        if len(seg) > 2: u += "&waypoints=" + "%7C".join(urllib.parse.quote(p, safe="") for p in seg[1:-1])
        urls.append(u)
    return urls

# ---------- OSRM + planning ----------
_cache = {}
def osrm_routes(pts, alternatives=False, timeout=20):
    """pts: [(lat, lon), ...] -> list of {'coords': [(lon, lat)...], 'min', 'mi'} (first = fastest). [] when OSRM fails."""
    key = ";".join("%.5f,%.5f" % (p[1], p[0]) for p in pts) + ("|alt" if alternatives else "")
    if key in _cache: return _cache[key]
    url = OSRM + key.split("|")[0] + "?overview=full&geometries=geojson&steps=false" + ("&alternatives=3" if alternatives else "")
    out = []
    for attempt in range(2):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=timeout) as r: j = json.loads(r.read())
            if j.get("code") == "Ok": out = [{"coords": [tuple(c) for c in x["geometry"]["coordinates"]], "min": x["duration"] / 60.0, "mi": x["distance"] / 1609.344} for x in j["routes"]]; break
        except Exception: time.sleep(1.5)
    if out: _cache[key] = out
    return out

def _score(rt, index): rt["cams"] = index.near(rt["coords"]); rt["n"] = len(rt["cams"]); return rt

def avoid_leg(a, b, index, max_detours=4, max_via=4):
    """best camera-avoiding route from a to b ((lat, lon) each).
    -> {'fast': route, 'chosen': route, 'vias': [(lat, lon)], 'extra_min': float} or None when OSRM is unreachable. Routes carry 'cams' (indices) and 'n'."""
    rs = osrm_routes([a, b], True)
    if not rs: return None
    for r in rs: _score(r, index)
    fast = rs[0]; chosen = choose(fast, rs[1:])
    if chosen["n"] > 0 and max_detours > 0:
        cands = []
        for v in detour_vias(fast["coords"], fast["cams"], index)[:max_detours]:
            dr = osrm_routes([a, v, b], False)
            if dr: cands.append(_score(dr[0], index))
        chosen = choose(fast, rs[1:] + cands)
    vias = pick_waypoints(chosen["coords"], fast["coords"], max_via) if chosen is not fast else []
    return {"fast": fast, "chosen": chosen, "vias": vias, "extra_min": chosen["min"] - fast["min"]}

def plan(points, index, **kw):
    """points: ordered [(lat, lon), ...] (origin, stops..., back to origin) -> per-leg results + totals + Google Maps URLs.
    Totals count each camera once. 'urls' list has several entries when the route needs more than 9 waypoints (tell the user to open them in order)."""
    legs = []
    for k in range(len(points) - 1):
        L = avoid_leg(points[k], points[k + 1], index, **kw)
        if L is None: return None
        legs.append(L)
    trim_trip(legs)
    fast_c = set(); av_c = set()
    for L in legs: fast_c |= set(L["fast"]["cams"]); av_c |= set(L["chosen"]["cams"])
    def build(cap):
        seq = ["%.6f,%.6f" % points[0]]
        for k, L in enumerate(legs):
            vias = pick_waypoints(L["chosen"]["coords"], L["fast"]["coords"], cap) if L["chosen"] is not L["fast"] else []
            seq += ["%.6f,%.6f" % v for v in vias] + ["%.6f,%.6f" % points[k + 1]]
        return seq
    seq = build(4); urls = maps_urls(seq)
    cap = 3
    while cap >= 1 and len(urls) > 1 and len(chunk_points(seq)[-1]) == 2:   # last link would be a one-hop stub: use fewer via points
        seq = build(cap); urls = maps_urls(seq); cap -= 1
    return {"legs": legs, "fast_cameras": len(fast_c), "avoid_cameras": len(av_c), "fast_min": sum(L["fast"]["min"] for L in legs),
            "avoid_min": sum(L["chosen"]["min"] for L in legs), "extra_min": sum(L["chosen"]["min"] - L["fast"]["min"] for L in legs), "urls": urls, "parts": len(urls)}

if __name__ == "__main__":
    import sys
    pts = [tuple(map(float, a.split(","))) for a in sys.argv[1:]]
    if len(pts) < 2: sys.exit("usage: alpr_route.py 'lat,lon' 'lat,lon' [...]")
    r = plan(pts, CamIndex.from_file())
    if not r: sys.exit("OSRM unreachable")
    print("fastest: %d cameras, %.0f min | avoid: %d cameras, +%.1f min" % (r["fast_cameras"], r["fast_min"], r["avoid_cameras"], r["extra_min"]))
    for u in r["urls"]: print(u)
