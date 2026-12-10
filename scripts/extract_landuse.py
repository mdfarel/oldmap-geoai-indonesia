"""Land use and building footprints read off a colour-printed old map, as georeferenced vectors.

  python3 scripts/extract_landuse.py <layer> [preview.jpg]   -> data/extract/<layer>/<class>.geojson, summary.json

Each class is a flat printing ink of the sheet's legend, picked by colour rule (RULES), cleaned (median filter, opening,
minimum size), traced to polygons in scan pixels and carried to the ground by the same fit the tiles use
(scripts/georef.py). Areas are computed on the ground from the fit's pixel size.

Classes drawn as scattered symbols (SYMBOLS) are read in two steps: the symbols are found (a palm by matching a template
cut from the sheet and refined on its own first matches; marsh dashes as short dark horizontal strokes), then their
density is smoothed and the area above a threshold becomes the zone. A zone is the ground the symbol pattern covers,
with edges good to about one symbol spacing; it does not follow the parcel lines."""
import json, os, sys
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
from scipy.signal import fftconvolve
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
    "kampung":        {"label": "Kampung (Kampoeng)", "min": 400, "rule": lambda r, g, b: (g - b > 28) & (r < 175) & (abs(r - g) < 18) & (g > 100)},
    # the blue fill is pale and the paper tone drifts across the scan, so a fixed colour cut catches the sea in one corner and
    # misses the river in another: "local" rules get d = (r - b) minus the paper's own r - b around that spot
    "perairan":       {"label": "Laut, sungai, kanal (isian biru)", "min": 300, "local": lambda r, g, b, d: (d < -12) & (np.minimum(np.minimum(r, g), b) > 135),
                       "marsh": "lahan_basah"},   # blue fill strewn with reed symbols is marsh, not open water: that part moves to this zone class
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

# symbol classes: "palm" = template at (x, y) in the scan, half size (hw, hh), NCC threshold; "dash" = stroke width range in px.
# "gap" is the usual spacing between symbols in px; it sets the smoothing and the density threshold. min in m2.
SYMBOLS = {"pdg-1915": {
    "kebun_kelapa": {"label": "Lahan berpohon kelapa (Klapperboomen)", "kind": "palm", "at": (1115, 1010), "half": (10, 12), "thr": 0.62, "gap": 80, "min": 3000},
    "lahan_basah":  {"label": "Lahan basah (Drasland)", "kind": "dash", "w": (18, 45), "gap": 34, "min": 3000},
},
# full-resolution scan: palms as on Padang; marsh (Moeras) is printed as blue strokes, rice field (Sawah) as a fine pale
# blue-green hatch that only shows as a tint of the paper once averaged, so the marsh zone is taken out of the tint zone
"mks-1916": {
    # road-edge ticks and fence marks look like small palms: matches with road casing red or kampung green around them are dropped
    "kebun_kelapa": {"label": "Lahan berpohon kelapa (Klappertuin)", "kind": "palm", "at": (3589, 4715), "half": (8, 11), "thr": 0.62, "gap": 70, "min": 3000,
                     "avoid": lambda r, g, b: (r - g > 30) | ((g - b > 40) & (r < 205))},
    # both are a tint of the paper once averaged (the shallow-sea shading along the coast is greener, r < g, and is left out); the hatch has energy in both directions, marsh strokes only across the rows
    "rawa":         {"label": "Rawa (Moeras)", "kind": "tint", "sea": "west", "rule": lambda r, g, b: (r - g > -1) & (r - g < 4.5) & (g - b > 12) & (g - b < 32) & (r > 185),
                     "tex": lambda ex, ey: (ey > 80) & (ey > 4 * ex), "min": 3000},
    "sawah":        {"label": "Sawah", "kind": "tint", "sea": "west", "rule": lambda r, g, b: (r - g > -1) & (r - g < 3.5) & (g - b > 12) & (g - b < 32) & (r > 190),
                     "tex": lambda ex, ey: (ex > 25) & (ey < 3 * ex), "min": 5000},
}}

def _ncc(img, t):
    t = t - t.mean()
    num = fftconvolve(img, t[::-1, ::-1], mode="same")
    m = ndi.uniform_filter(img, t.shape); v = ndi.uniform_filter(img * img, t.shape) - m * m
    out = num / (np.sqrt(np.maximum(v, 1e-6) * t.size) * np.sqrt((t * t).sum()) + 1e-6)
    out[v < 0.25 * t.var()] = 0   # blank paper: too little ink under the window for a match to mean anything
    return out

def _match(ink, t, thr, T=2048, O=32):
    pts = []
    for y0 in range(0, ink.shape[0], T):
        for x0 in range(0, ink.shape[1], T):
            ya, xa = max(0, y0 - O), max(0, x0 - O); c = _ncc(ink[ya:y0 + T + O, xa:x0 + T + O], t)
            for y, x in zip(*np.nonzero((c == ndi.maximum_filter(c, 15)) & (c > thr))):
                if y0 <= y + ya < y0 + T and x0 <= x + xa < x0 + T: pts.append((x + xa, y + ya))
    return pts

def find_symbols(rgb, c):
    dark = rgb.max(2)
    if c["kind"] == "palm":
        ink = (dark < 120).astype(np.float32); (x, y), (hw, hh) = c["at"], c["half"]
        t = ink[y - hh:y + hh + 1, x - hw:x + hw + 1]; h, w = t.shape
        first = [p for p in _match(ink, t, 0.6) if h < p[1] < ink.shape[0] - h and w < p[0] < ink.shape[1] - w]
        t = np.mean([ink[Y - h // 2:Y - h // 2 + h, X - w // 2:X - w // 2 + w] for X, Y in first], 0)   # the sheet's own average palm
        return _match(ink, t, c["thr"])
    lab, n = ndi.label(dark < 150); out = []
    for i, sl in enumerate(ndi.find_objects(lab)):
        h, w = sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
        if c["w"][0] <= w <= c["w"][1] and h <= 5 and (lab[sl] == i + 1).mean() > 0.6: out.append(((sl[1].start + sl[1].stop) / 2, (sl[0].start + sl[0].stop) / 2))
    return out

def zone(pts, shape, c, face, k=8):
    """Smoothed symbol density on a grid of k px; kept where it exceeds 0.3 of a regular pattern at the usual spacing."""
    g = np.zeros((shape[0] // k + 1, shape[1] // k + 1), np.float32)
    for x, y in pts: g[int(y) // k, int(x) // k] += 1
    d = ndi.gaussian_filter(g, 0.75 * c["gap"] / k) / (k * k)
    m = d > 0.3 / c["gap"] ** 2
    return m & face[::k, ::k][:m.shape[0], :m.shape[1]] if face[::k, ::k].shape == m.shape else m & np.pad(face[::k, ::k], ((0, m.shape[0] - face[::k, ::k].shape[0]), (0, m.shape[1] - face[::k, ::k].shape[1])))

def seaward(lid):
    """Tint classes pick up slivers of sea shading off the coast. A class with "sea": "west" keeps only the polygons that have
    kampung somewhere to their west at the same latitude (within 0.05 degree), which is true of land on that sheet and never of sea."""
    from shapely.geometry import box
    from shapely.ops import unary_union
    d = f"data/extract/{lid}"; sm = json.load(open(f"{d}/summary.json"))
    for cid, c in SYMBOLS.get(lid, {}).items():
        if c.get("sea") != "west": continue
        land = unary_union([shape(f["geometry"]) for f in json.load(open(f"{d}/kampung.geojson"))["features"]])
        g = json.load(open(f"{d}/{cid}.geojson")); keep = []
        for f in g["features"]:
            x0, y0, x1, y1 = shape(f["geometry"]).bounds
            if box(x0 - 0.05, y0, x0, y1).intersects(land): keep.append(f)
        g["features"] = keep; json.dump(g, open(f"{d}/{cid}.geojson", "w"))
        sm["classes"][cid].update(poligon=len(keep), luas_ha=round(sum(f["properties"]["luas_m2"] for f in keep) / 1e4, 2))
        print(f"{cid:16} {len(keep):4d} zona setelah serpihan laut dibuang, {sm['classes'][cid]['luas_ha']:.2f} ha")
    json.dump(sm, open(f"{d}/summary.json", "w"), ensure_ascii=False, indent=1)

def main(lid, preview=None):
    j = json.load(open(f"data/iiif/{lid}.gcp.json")); cat = {l["id"]: l for l in json.load(open("data/catalog.src.json"))["layers"]}
    # a full-resolution copy (scripts/fetch_full.py) is read instead of the capped download when it exists; control points,
    # keep and cut polygons are scaled to it, and SYMBOLS coordinates for that layer are in its pixels
    full = f"data/iiif/{lid}.full.jpg"; f = 1.0
    if os.path.exists(full): f = 1 / json.load(open(f"data/iiif/{lid}.size.json"))["scale"]
    M, rep = choose([(p["px"][0] * f, p["px"][1] * f, *p["lonlat"]) for p in j["gcp"]], cat[lid].get("fit")); mpp = rep["mpp"]
    im = Image.open(full if f > 1 else f"data/iiif/{lid}.jpg").convert("RGB"); W, H = im.size
    j["keep"] = [[(q[0] * f, q[1] * f) for q in p] for p in j["keep"]]; j["cut"] = [[(q[0] * f, q[1] * f) for q in p] for p in j.get("cut", [])]
    m = Image.new("L", (W, H), 0); d = ImageDraw.Draw(m)
    for p in j["keep"]: d.polygon([tuple(q) for q in p], fill=255)
    for p in j.get("cut", []): d.polygon([tuple(q) for q in p], fill=0)
    face = np.asarray(m) > 0
    a = ndi.median_filter(np.asarray(im), size=(5, 5, 1)).astype(np.int16); r, g, b = a[..., 0], a[..., 1], a[..., 2]
    def ground(x, y, z=None):
        X = M[0, 0] * x + M[0, 1] * y + M[0, 2]; Y = M[1, 0] * x + M[1, 1] * y + M[1, 2]
        return np.degrees(X / R), np.degrees(2 * np.arctan(np.exp(Y / R)) - np.pi / 2)
    os.makedirs(f"data/extract/{lid}", exist_ok=True); summary = {"layer": lid, "fit": rep["fit"], "rmse_m": rep["rmse_m"], "m_per_px": mpp, "classes": {}}
    prev = np.asarray(im).copy() // 3 + 170 if preview else None; TINT = {"bangunan_batu": (200, 0, 0), "bangunan_kayu": (225, 150, 0), "blok_pertokoan": (230, 90, 140), "kampung": (60, 150, 40), "perairan": (40, 110, 220), "kebun_kelapa": (0, 150, 130), "lahan_basah": (90, 150, 230), "rawa": (90, 150, 230), "sawah": (200, 190, 40)}
    moved = {}
    for k, (cid, c) in enumerate(RULES[lid].items()):
        if "local" in c:
            i = (r - b).astype(np.float32); sm = ndi.zoom(i, 1 / 24, order=1); bg = ndi.percentile_filter(sm, 60, size=41)   # paper tone over about 1,000 px
            mask = c["local"](r, g, b, i - ndi.zoom(bg, (H / bg.shape[0], W / bg.shape[1]), order=1)) & face
        else: mask = c["rule"](r, g, b) & face
        mask = ndi.binary_closing(ndi.binary_opening(mask, iterations=c.get("open", 2)), iterations=2)
        lab, n = ndi.label(mask); px = ndi.sum(mask, lab, range(1, n + 1)); keep = np.flatnonzero(px * mpp * mpp >= c["min"]) + 1
        mask = np.isin(lab, keep)
        if c["min"] >= 150: mask = ndi.binary_fill_holes(ndi.binary_closing(mask, iterations=4)) if cid != "perairan" else ndi.binary_closing(mask, iterations=4)
        if "marsh" in c:   # open water carries no symbols; where dark ink is dense well inside the fill, the sheet means marsh
            inner = ndi.binary_erosion(ndi.binary_fill_holes(mask), iterations=5); inkm = (np.asarray(im).max(2) < 120) & inner
            dens = ndi.gaussian_filter(inkm.astype(np.float32), 30) / (ndi.gaussian_filter(inner.astype(np.float32), 30) + 1e-3)
            wet = ndi.binary_opening(inner & (dens > 0.03), iterations=30); wet = ndi.binary_dilation(wet, iterations=34) & ndi.binary_fill_holes(mask)   # wide fields only: channels with a name printed in them stay water
            lab, n = ndi.label(wet); px = ndi.sum(wet, lab, range(1, n + 1)); wet = np.isin(lab, np.flatnonzero(px * mpp * mpp >= 5000) + 1)
            moved[c["marsh"]] = wet; mask &= ~wet; print(f"{cid:16} {wet.sum() * mpp * mpp / 1e4:.2f} ha isian biru bersimbol dipindah ke {c['marsh']}")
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
    raw = np.asarray(im); K = 8; zones = {}; h8, w8 = H // K, W // K
    blk = lambda x: x[:h8 * K, :w8 * K].reshape(h8, K, w8, K).mean((1, 3))     # mean over K x K px cells
    for cid, c in SYMBOLS.get(lid, {}).items():
        if c["kind"] in ("palm", "dash"):
            pts = [p for p in find_symbols(raw, c) if face[int(p[1]), int(p[0])]]
            if "avoid" in c:
                def near(p, n=12):
                    w = raw[max(0, int(p[1]) - n):int(p[1]) + n + 1, max(0, int(p[0]) - n):int(p[0]) + n + 1].astype(np.int16)
                    return c["avoid"](w[..., 0], w[..., 1], w[..., 2]).mean() > 0.03
                pts = [p for p in pts if not near(p)]
            zm = zone(pts, (H, W), c, face, K)[:h8, :w8]
        else:
            if "tex8" not in zones:   # averaged colour and directional texture energy per cell, shared by the tint classes
                zones["rgb8"] = [ndi.gaussian_filter(blk(raw[..., i].astype(np.float32)), 1.5) for i in range(3)]; gch = raw[..., 1].astype(np.float32)
                ex = np.zeros((H, W), np.float32); ex[:, 1:] = np.diff(gch, axis=1) ** 2; ey = np.zeros((H, W), np.float32); ey[1:] = np.diff(gch, axis=0) ** 2
                zones["tex8"] = [ndi.gaussian_filter(blk(ex), 2), ndi.gaussian_filter(blk(ey), 2)]; del ex, ey, gch
            zm = c["rule"](*zones["rgb8"]) & c["tex"](*zones["tex8"])
            zm = ndi.binary_closing(ndi.binary_opening(zm, iterations=2), iterations=3) & (blk(face.astype(np.float32)) > 0.5); pts = []
        if cid in moved: zm = zm | (blk(moved[cid].astype(np.float32)) > 0.5)
        zones[cid] = zm; feats = []
        for geom, v in features.shapes(zm.astype(np.uint8), mask=zm):
            sh = shp_transform(lambda x, y, z=None: (np.asarray(x) * K, np.asarray(y) * K), shape(geom)).simplify(K)
            if sh.is_empty or sh.area * mpp * mpp < c["min"]: continue
            feats.append({"type": "Feature", "properties": {"kelas": cid, "luas_m2": round(sh.area * mpp * mpp, 1)}, "geometry": mapping(shp_transform(ground, sh))})
        json.dump({"type": "FeatureCollection", "name": f"{lid}_{cid}", "features": feats}, open(f"data/extract/{lid}/{cid}.geojson", "w"), separators=(",", ":"))
        ha = sum(f["properties"]["luas_m2"] for f in feats) / 1e4
        summary["classes"][cid] = {"label": c["label"], "poligon": len(feats), "luas_ha": round(ha, 2), "simbol": len(pts)}   # "simbol" marks a zone class (0 = read from tint or strokes)
        print(f"{cid:15} {len(feats):5d} zona {ha:8.2f} ha dari {len(pts)} simbol")
        if preview:
            big = np.kron(zm, np.ones((K, K), bool))[:H, :W]; pad = np.zeros((H, W), bool); pad[:big.shape[0], :big.shape[1]] = big
            prev[pad] = (prev[pad] * 0.55 + np.array(TINT[cid]) * 0.45).astype(prev.dtype)
    json.dump(summary, open(f"data/extract/{lid}/summary.json", "w"), ensure_ascii=False, indent=1)
    seaward(lid)
    if preview: Image.fromarray(prev.astype(np.uint8)).save(preview, quality=85)

if __name__ == "__main__": main(*sys.argv[1:3])
