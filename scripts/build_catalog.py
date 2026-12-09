"""catalog.src.json + data/work/*.meta.json + data/stories.src.json -> public/data/catalog.json"""
import json, os, time
src = json.load(open("data/catalog.src.json")); stories = json.load(open("data/stories.src.json"))
layers = []
for L in src["layers"]:
    mp = f"data/work/{L['id']}.meta.json"
    if not os.path.exists(mp): print("skip (no tiles)", L["id"]); continue
    m = json.load(open(mp)); L = dict(L)
    for k in ("bounds", "minzoom", "maxzoom", "gcp", "fit", "rmse_m", "max_m", "loo_m", "own_gcp", "dates", "scenes"):
        if k in m: L[k] = m[k]
    L.pop("src", None)
    if L["kind"] == "allmaps" and not L.get("own_gcp"): L["georef"] = f"https://viewer.allmaps.org/?url=https%3A%2F%2Fannotations.allmaps.org%2Fmaps%2F{L['allmaps']}"
    layers.append(L)
cities = []
for C in src["cities"]:
    C = dict(C); C.update(stories.get(C["id"], {}))
    have = {L["id"] for L in layers}
    C["story"] = [ch for ch in C.get("story", []) if ch["a"] in have and ch["b"] in have]
    if any(L["city"] == C["id"] for L in layers): cities.append(C)
out = {"version": time.strftime("%Y%m%d%H%M"), "cities": cities, "layers": layers}
json.dump(out, open("public/data/catalog.json", "w"), ensure_ascii=False, separators=(",", ":"))
print(len(cities), "cities,", len(layers), "layers")
