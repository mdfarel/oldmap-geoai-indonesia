"""Helpers for tying old maps to OpenStreetMap by eye.

  python3 scripts/osmkit.py fetch <city> [...]                      roads, rail, rivers, coast and water of the city bbox
                                                                     from Overpass -> data/work/osm/<city>.json
  python3 scripts/osmkit.py grid <city> lon0 lat0 lon1 lat1 step out.jpg [names]
                                                                     OSM lines in a lon/lat window with a labelled grid
  python3 scripts/osmkit.py qa <layer> out.jpg [lon0 lat0 lon1 lat1] warped old map (data/work/<layer>_3857.tif) with OSM
                                                                     lines on top and its GCPs as numbered crosses
  python3 scripts/osmkit.py pix <layer> x0 y0 x1 y1 step out.jpg     crop of the downloaded scan with a pixel grid
  python3 scripts/osmkit.py fit <layer>                              per-GCP residuals of the chosen fit (Helmert or affine) and leave-one-out error
"""
import json, math, os, sys, time, urllib.parse, urllib.request
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image, ImageDraw
Image.MAX_IMAGE_PIXELS = None
UA = {"User-Agent": "oldmap.geoai.id georeference build (https://oldmap.geoai.id)"}
cat = json.load(open("data/catalog.src.json"))
CITY = {c["id"]: c for c in cat["cities"]}
LAYER = {l["id"]: l for l in cat["layers"]}

def fetch(city):
    w, s, e, n = CITY[city]["bbox"]
    q = f"""[out:json][timeout:180];(way["highway"~"^(motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street|service|pedestrian|track|footway|path)"]({s},{w},{n},{e});
way["railway"~"^(rail|abandoned|disused|tram)"]({s},{w},{n},{e});way["waterway"]({s},{w},{n},{e});way["natural"~"^(coastline|water)"]({s},{w},{n},{e});
way["man_made"~"^(pier|breakwater|groyne)"]({s},{w},{n},{e});way["historic"]({s},{w},{n},{e});way["leisure"~"^(park|stadium)"]({s},{w},{n},{e}););out geom;"""
    for k in range(5):
        try:
            r = urllib.request.urlopen(urllib.request.Request("https://overpass-api.de/api/interpreter",
                data=urllib.parse.urlencode({"data": q}).encode(), headers=UA), timeout=300).read(); break
        except Exception as ex:
            err = ex; time.sleep(20 * (k + 1))
    else: raise RuntimeError(err)
    els = json.loads(r)["elements"]
    ways = [{"t": e.get("tags", {}), "g": [(p["lon"], p["lat"]) for p in e["geometry"]]} for e in els if e.get("geometry")]
    os.makedirs("data/work/osm", exist_ok=True)
    json.dump(ways, open(f"data/work/osm/{city}.json", "w"))
    print(city, len(ways), "ways")

def style(t):
    h = t.get("highway")
    if h in ("motorway", "trunk", "primary"): return (220, 30, 30), 3
    if h in ("secondary", "tertiary"): return (230, 80, 30), 2
    if h in ("track", "footway", "path", "service"): return (240, 150, 120), 1
    if h: return (235, 60, 60), 1
    if "railway" in t: return (20, 20, 20), 2
    if t.get("natural") == "coastline": return (0, 60, 220), 3
    if "waterway" in t or t.get("natural") == "water": return (0, 120, 255), 2
    if "historic" in t: return (150, 0, 180), 2
    return (0, 150, 60), 1

def draw_osm(im, city, box, names=False):
    lon0, lat0, lon1, lat1 = box; W, H = im.size; d = ImageDraw.Draw(im)
    X = lambda lon: (lon - lon0) / (lon1 - lon0) * W; Y = lambda lat: (lat1 - lat) / (lat1 - lat0) * H
    seen = set()
    for w in json.load(open(f"data/work/osm/{city}.json")):
        g = w["g"]
        if max(p[0] for p in g) < lon0 or min(p[0] for p in g) > lon1 or max(p[1] for p in g) < lat0 or min(p[1] for p in g) > lat1: continue
        c, k = style(w["t"]); d.line([(X(a), Y(b)) for a, b in g], fill=c, width=k)
        # label each name once, main roads, rail, rivers and historic features only
        nm = w["t"].get("name")
        if names and nm and nm not in seen and (k >= 2 or "historic" in w["t"]):
            a, b = g[len(g) // 2]
            if lon0 < a < lon1 and lat0 < b < lat1:
                seen.add(nm); d.text((X(a) + 2, Y(b) + 2), nm[:28], fill=(90, 0, 0))

def draw_grid(im, box, step):
    lon0, lat0, lon1, lat1 = box; W, H = im.size; d = ImageDraw.Draw(im)
    k = math.ceil(lon0 / step) * step
    while k < lon1:
        x = (k - lon0) / (lon1 - lon0) * W; d.line([(x, 0), (x, H)], fill=(160, 160, 0)); d.text((x + 2, 2), f"{k:.4f}", fill=(120, 120, 0)); k += step
    k = math.ceil(lat0 / step) * step
    while k < lat1:
        y = (lat1 - k) / (lat1 - lat0) * H; d.line([(0, y), (W, y)], fill=(160, 160, 0)); d.text((2, y + 2), f"{k:.4f}", fill=(120, 120, 0)); k += step

def canvas(box, width=1400):
    lon0, lat0, lon1, lat1 = box
    H = int(width * (lat1 - lat0) / ((lon1 - lon0) * math.cos(math.radians((lat0 + lat1) / 2))))
    return Image.new("RGB", (width, H), "white")

def qa(lid, out, box=None):
    import rasterio
    from rasterio.warp import reproject, Resampling, transform_bounds
    from rasterio.transform import from_bounds
    tif = f"data/work/{lid}_3857.tif"
    with rasterio.open(tif) as s:
        if not box: box = transform_bounds(s.crs, "EPSG:4326", *s.bounds)
        im = canvas(box); W, H = im.size; dst = np.zeros((4, H, W), np.uint8)
        reproject(s.read(), dst, src_transform=s.transform, src_crs=s.crs, dst_transform=from_bounds(*box, W, H), dst_crs="EPSG:4326", resampling=Resampling.bilinear)
    a = dst[3:4] / 255.0
    rgb = (dst[:3] * a + 255 * (1 - a)).astype(np.uint8).transpose(1, 2, 0)
    im = Image.fromarray(rgb); draw_osm(im, LAYER[lid]["city"], box)
    j = f"data/iiif/{lid}.gcp.json"
    if os.path.exists(j):
        d = ImageDraw.Draw(im); lon0, lat0, lon1, lat1 = box
        for i, p in enumerate(json.load(open(j))["gcp"]):
            x = (p["lonlat"][0] - lon0) / (lon1 - lon0) * W; y = (lat1 - p["lonlat"][1]) / (lat1 - lat0) * H
            d.line([(x - 9, y), (x + 9, y)], fill=(0, 200, 0), width=3); d.line([(x, y - 9), (x, y + 9)], fill=(0, 200, 0), width=3)
            d.text((x + 6, y + 4), str(i), fill=(0, 120, 0))
    im.save(out, quality=88); print(out, im.size, "box", [round(v, 5) for v in box])

def pix(lid, x0, y0, x1, y1, step, out):
    im = Image.open(f"data/iiif/{lid}.jpg").convert("RGB").crop((x0, y0, x1, y1))
    s = min(1.0, 1400 / max(im.size)); im = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS)
    d = ImageDraw.Draw(im)
    for x in range(math.ceil(x0 / step) * step, x1, step):
        u = (x - x0) * s; d.line([(u, 0), (u, im.height)], fill=(0, 160, 255)); d.text((u + 2, 2), str(x), fill=(0, 0, 255))
    for y in range(math.ceil(y0 / step) * step, y1, step):
        v = (y - y0) * s; d.line([(0, v), (im.width, v)], fill=(0, 160, 255)); d.text((2, v + 2), str(y), fill=(0, 0, 255))
    im.save(out, quality=88); print(out, im.size, "scale", round(s, 4))

def gcps_of(lid):
    j = f"data/iiif/{lid}.gcp.json"
    if os.path.exists(j): return [(*p["px"], *p["lonlat"], p.get("name", "")) for p in json.load(open(j))["gcp"]]
    a = json.load(open(f"data/iiif/{lid}.json")); k = json.load(open(f"data/iiif/{lid}.size.json"))["scale"]
    return [(f["properties"]["resourceCoords"][0] * k, f["properties"]["resourceCoords"][1] * k, *f["geometry"]["coordinates"], "") for f in a["body"]["features"]]

def fit(lid):
    """Residuals of the fit the build will use (scripts/georef.py), and of the other one for comparison."""
    from georef import choose
    g = gcps_of(lid); pts = [p[:4] for p in g]
    M, r = choose(pts, LAYER[lid].get("fit")); o = choose(pts, "affine" if r["fit"] == "helmert" else "helmert")[1] if len(g) > 3 else None
    print(f"{lid}: {len(g)} GCPs, {r['fit']} RMSE {r['rmse_m']} m, max {r['max_m']} m, leave-one-out {r['loo_m']} m, 1 px = {r['mpp']} m, affine scale ratio {r['aniso']}")
    if o: print(f"  ({o['fit']} would give RMSE {o['rmse_m']} m, leave-one-out {o['loo_m']} m)")
    for i, p in enumerate(g): print(f"  {i:2d} {r['res_m'][i]:7.1f} m  {p[4]}")

if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "fetch": [fetch(c) for c in a[1:]]
    elif a[0] == "grid":
        box = tuple(map(float, a[2:6])); im = canvas(box); draw_osm(im, a[1], box, names=len(a) > 8); draw_grid(im, box, float(a[6])); im.save(a[7], quality=88); print(a[7], im.size)
    elif a[0] == "qa": qa(a[1], a[2], tuple(map(float, a[3:7])) if len(a) > 6 else None)
    elif a[0] == "pix": pix(a[1], *map(int, a[2:7]), a[7])
    elif a[0] == "fit": fit(a[1])
