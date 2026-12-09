"""catalog.src.json + data/work/*.meta.json + data/stories.src.json -> public/data/catalog.json"""
import json, os, re, time
src = json.load(open("data/catalog.src.json")); stories = json.load(open("data/stories.src.json"))
layers = []
for L in src["layers"]:
    mp = f"data/work/{L['id']}.meta.json"
    if not os.path.exists(mp): print("skip (no tiles)", L["id"]); continue
    m = json.load(open(mp)); L = dict(L)
    for k in ("bounds", "minzoom", "maxzoom", "gcp", "fit", "rmse_m", "max_m", "loo_m", "own_gcp", "dates", "scenes"):
        if k in m: L[k] = m[k]
    L.pop("src", None)
    ex = f"data/extract/{L['id']}/summary.json"
    if os.path.exists(ex):   # land use read off the sheet (scripts/extract_landuse.py): one GeoJSON for the app, classes for its legend
        sm = json.load(open(ex)); feats = []
        for cid in sorted(sm["classes"], key=lambda k: "simbol" not in sm["classes"][k]): feats += json.load(open(f"data/extract/{L['id']}/{cid}.geojson"))["features"]
        os.makedirs("public/data/extract", exist_ok=True)
        txt = json.dumps({"type": "FeatureCollection", "features": feats}, separators=(",", ":"))
        open(f"public/data/extract/{L['id']}.geojson", "w").write(re.sub(r"(\d+\.\d{6})\d+", r"\1", txt))
        L["landuse"] = [{"id": cid, "label": v["label"].split(" (")[0], "n": v["poligon"], "ha": v["luas_ha"], **({"zona": True} if "simbol" in v else {})} for cid, v in sm["classes"].items()]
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
