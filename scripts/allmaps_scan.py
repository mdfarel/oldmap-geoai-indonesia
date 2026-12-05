"""Scan Allmaps for georeferenced maps around Indonesian cities; keep city-scale ones (footprint < 60 km wide).
-> data/allmaps/candidates.json"""
import json, math, urllib.request, urllib.parse, numpy as np, time
CITIES = {
 "jakarta": [(-6.13,106.81),(-6.17,106.83),(-6.20,106.84),(-6.23,106.87),(-6.11,106.88),(-6.15,106.76)],
 "bogor": [(-6.60,106.80)], "bandung": [(-6.91,107.61),(-6.93,107.60)], "semarang": [(-6.97,110.42),(-6.99,110.41)],
 "surabaya": [(-7.25,112.74),(-7.21,112.73),(-7.28,112.75)], "yogyakarta": [(-7.80,110.36)], "surakarta": [(-7.57,110.82)],
 "malang": [(-7.98,112.63)], "medan": [(3.59,98.67)], "padang": [(-0.95,100.36)], "palembang": [(-2.98,104.76)],
 "makassar": [(-5.13,119.41)], "ambon": [(-3.70,128.18)], "manado": [(1.49,124.84)], "cirebon": [(-6.71,108.56)],
 "banda_aceh": [(5.55,95.32)], "pontianak": [(-0.03,109.33)], "banjarmasin": [(-3.32,114.59)], "kupang": [(-10.17,123.6)],
}
def get(url):
    for k in range(4):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "geo-research-bot/1.0"}), timeout=60))
        except Exception as e:
            time.sleep(2 + 3 * k)
    return []
out = {}
for city, pts in CITIES.items():
    for lat, lon in pts:
        d = get("https://api.allmaps.org/maps?" + urllib.parse.urlencode({"intersects": f"{lat},{lon}", "limit": 500}))
        if not isinstance(d, list): continue
        for x in d:
            g = x.get("gcps", [])
            if len(g) < 3: continue
            P = np.array([q["resource"] for q in g], float); G = np.array([q["geo"] for q in g], float)
            A = np.c_[P, np.ones(len(P))]
            try: M, *_ = np.linalg.lstsq(A, G, rcond=None)
            except Exception: continue
            mask = x["resource"].get("mask") or [[0,0],[x["resource"]["width"],0],[x["resource"]["width"],x["resource"]["height"]],[0,x["resource"]["height"]]]
            F = np.c_[np.array(mask, float), np.ones(len(mask))] @ M
            w_km = (F[:,0].max()-F[:,0].min())*111*math.cos(math.radians(lat)); h_km = (F[:,1].max()-F[:,1].min())*111
            mid = x["id"].split("/")[-1]
            if mid in out: out[mid]["cities"].add(city); continue
            r = x["resource"]; lab = ""
            try: lab = list(r["partOf"][0]["partOf"][0]["label"].values())[0][0]
            except Exception:
                try: lab = list(r["partOf"][0]["label"].values())[0][0]
                except Exception: pass
            out[mid] = {"id": mid, "cities": {city}, "image": r["id"], "w": r.get("width"), "h": r.get("height"), "ngcp": len(g),
                        "w_km": round(w_km,1), "h_km": round(h_km,1), "label": lab.strip()[:150],
                        "manifest": (r.get("partOf") or [{}])[0].get("partOf", [{}])[0].get("id") if r.get("partOf") else None,
                        "canvas": (r.get("partOf") or [{}])[0].get("id") if r.get("partOf") else None,
                        "bbox": [round(F[:,0].min(),4), round(F[:,1].min(),4), round(F[:,0].max(),4), round(F[:,1].max(),4)]}
    print(city, sum(1 for v in out.values() if city in v["cities"]), flush=True)
for v in out.values(): v["cities"] = sorted(v["cities"])
json.dump(sorted(out.values(), key=lambda v: (v["cities"][0], v["w_km"])), open("data/allmaps/candidates.json", "w"), indent=1)
city_scale = [v for v in out.values() if v["w_km"] < 60 and v["h_km"] < 60]
print("total", len(out), "city-scale", len(city_scale))
