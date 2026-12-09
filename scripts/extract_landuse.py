"""Land use and building footprints read off a colour-printed old map, as georeferenced vectors.

  python3 scripts/extract_landuse.py <layer> [preview.jpg]   -> data/extract/<layer>/<class>.geojson, summary.json

Each class is a flat printing ink of the sheet's legend, picked by colour rule (RULES), cleaned (median filter, opening,
minimum size), traced to polygons in scan pixels and carried to the ground by the same fit the tiles use
(scripts/georef.py). Areas are computed on the ground from the fit's pixel size. Classes drawn as symbols instead of a
flat ink (coconut gardens, rice fields, marsh) are not read here."""
import json, os, sys
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
from rasterio import features
from shapely.geometry import shape, mapping
from shapely.ops import transform as shp_transform
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from georef import choose, R
Image.MAX_IMAGE_PIXELS = None

# colour rules on median-filtered RGB (r, g, b as int arrays) -> boolean mask; min = smallest patch kept, in m2
RULES = {"pdg-1915": {
    "bangunan_batu":  {"label": "Bangunan batu (Steenen huizen)", "min": 12, "rule": lambda r, g, b: (r - g > 110) & (r > 150)},
    "bangunan_kayu":  {"label": "Bangunan kayu dan bambu (Houten- en bamboe huizen)", "min": 12, "rule": lambda r, g, b: (r - b > 95) & (r - g < 60) & (g > 150)},
    "blok_pertokoan": {"label": "Blok bangunan batu rapat (Kampung Cina, pasar)", "min": 150, "rule": lambda r, g, b: (r - g > 35) & (r - g < 85) & (r - b > 55) & (r - b < 110) & (r > 195)},
    "tegalan":        {"label": "Tegalan", "min": 400, "rule": lambda r, g, b: (g - b > 28) & (r < 175) & (abs(r - g) < 18) & (g > 100)},
    "perairan":       {"label": "Laut, sungai, kanal (isian biru)", "min": 300, "rule": lambda r, g, b: (r - b < 14) & (np.minimum(np.minimum(r, g), b) > 135) & (r < 200)},
},
"mdn-1913": {
    "bangunan_batu":  {"label": "Bangunan batu (Steenen gebouwen)", "min": 40, "open": 1, "rule": lambda r, g, b: (r - g > 50) & (r - b > 80) & (r > 180)},
    "bangunan_kayu":  {"label": "Bangunan kayu dan bambu (Houten, Bamboe gebouwen)", "min": 40, "open": 1, "rule": lambda r, g, b: (r - g > 12) & (r - g < 50) & (g - b > 70) & (r > 200)},
    "kampung":        {"label": "Kampung (Kampong)", "min": 1500, "rule": lambda r, g, b: (g - b > 42) & (r - g < 8) & (g > 150)},
},
"ygy-1925": {
    "bangunan_batu":  {"label": "Bangunan batu (Steenen gebouwen)", "min": 30, "rule": lambda r, g, b: ((r - g > 110) & (r > 150)) | ((r - g > 40) & (r - g < 85) & (r - b > 90) & (r - b < 140) & (r > 205))},
    "bangunan_kayu":  {"label": "Bangunan kayu dan bambu (Houten, Bamboe gebouwen)", "min": 30, "rule": lambda r, g, b: (r - b > 150) & (r - g > 30) & (r - g < 85)},
    "kampung":        {"label": "Kampung (Kampoeng)", "min": 1500, "rule": lambda r, g, b: (g - b > 38) & (r - g < 16) & (r < 205) & (g > 120)},
},
"mks-1916": {
    # buildings are printed in a salmon too close to the paper tone to separate by colour alone; not read here
    "kampung":        {"label": "Kampung (Kampoeng)", "min": 1500, "rule": lambda r, g, b: (g - b > 40) & (abs(r - g) < 12) & (g > 150)},
}}

def main(lid, preview=None):
    j = json.load(open(f"data/iiif/{lid}.gcp.json")); cat = {l["id"]: l for l in json.load(open("data/catalog.src.json"))["layers"]}
    M, rep = choose([(*p["px"], *p["lonlat"]) for p in j["gcp"]], cat[lid].get("fit")); mpp = rep["mpp"]
    im = Image.open(f"data/iiif/{lid}.jpg").convert("RGB"); W, H = im.size
    m = Image.new("L", (W, H), 0); d = ImageDraw.Draw(m)
    for p in j["keep"]: d.polygon([tuple(q) for q in p], fill=255)
    for p in j.get("cut", []): d.polygon([tuple(q) for q in p], fill=0)
    face = np.asarray(m) > 0
    a = ndi.median_filter(np.asarray(im), size=(5, 5, 1)).astype(np.int16); r, g, b = a[..., 0], a[..., 1], a[..., 2]
    def ground(x, y, z=None):
        X = M[0, 0] * x + M[0, 1] * y + M[0, 2]; Y = M[1, 0] * x + M[1, 1] * y + M[1, 2]
        return np.degrees(X / R), np.degrees(2 * np.arctan(np.exp(Y / R)) - np.pi / 2)
    os.makedirs(f"data/extract/{lid}", exist_ok=True); summary = {"layer": lid, "fit": rep["fit"], "rmse_m": rep["rmse_m"], "m_per_px": mpp, "classes": {}}
    prev = np.asarray(im).copy() // 3 + 170 if preview else None; TINT = {"bangunan_batu": (200, 0, 0), "bangunan_kayu": (225, 150, 0), "blok_pertokoan": (230, 90, 140), "tegalan": (150, 170, 40), "kampung": (60, 150, 40), "perairan": (40, 110, 220)}
    for k, (cid, c) in enumerate(RULES[lid].items()):
        mask = c["rule"](r, g, b) & face
        mask = ndi.binary_closing(ndi.binary_opening(mask, iterations=c.get("open", 2)), iterations=2)
        lab, n = ndi.label(mask); px = ndi.sum(mask, lab, range(1, n + 1)); keep = np.flatnonzero(px * mpp * mpp >= c["min"]) + 1
        mask = np.isin(lab, keep)
        if c["min"] >= 150: mask = ndi.binary_fill_holes(ndi.binary_closing(mask, iterations=4)) if cid != "perairan" else ndi.binary_closing(mask, iterations=4)
        feats = []
        for geom, v in features.shapes(mask.astype(np.uint8), mask=mask):
            s = shape(geom).simplify(1.5)
            if s.is_empty or s.area * mpp * mpp < c["min"]: continue
            feats.append({"type": "Feature", "properties": {"kelas": cid, "luas_m2": round(s.area * mpp * mpp, 1)}, "geometry": mapping(shp_transform(ground, s))})
        json.dump({"type": "FeatureCollection", "name": f"{lid}_{cid}", "features": feats}, open(f"data/extract/{lid}/{cid}.geojson", "w"), separators=(",", ":"))
        ha = sum(f["properties"]["luas_m2"] for f in feats) / 1e4
        summary["classes"][cid] = {"label": c["label"], "poligon": len(feats), "luas_ha": round(ha, 2)}
        print(f"{cid:15} {len(feats):5d} poligon {ha:8.2f} ha")
        if preview: prev[mask] = TINT[cid]
    json.dump(summary, open(f"data/extract/{lid}/summary.json", "w"), ensure_ascii=False, indent=1)
    if preview: Image.fromarray(prev.astype(np.uint8)).save(preview, quality=85)

if __name__ == "__main__": main(*sys.argv[1:3])
