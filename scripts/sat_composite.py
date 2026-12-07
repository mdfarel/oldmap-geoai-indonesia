"""Cloud-free true-colour composites per city from Planetary Computer.
  sat_composite.py s2|landsat|landsat7 [city ...]
S2: sentinel-2-l2a 2025-01..2026-11, SCL cloud mask, 10 m.  Landsat: landsat-c2-l2 Landsat 5 TM 1988-1993, QA_PIXEL mask, 30 m.
Landsat7: Landsat 7 ETM+ from mid 1999 to May 2003, before the Scan Line Corrector failed (later scenes have gaps), 30 m.
Per-band median of the clear pixels, same fixed reflectance stretch for both sensors so years compare fairly.
-> data/work/<layer>_3857.tif (RGBA) -> tiles/<layer>.pmtiles, data/work/<layer>.meta.json"""
import json, sys, numpy as np, rasterio, planetary_computer as pc
from concurrent.futures import ThreadPoolExecutor
from rasterio.vrt import WarpedVRT
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from pyproj import Transformer
from pystac_client import Client
from scipy.ndimage import binary_dilation
sys.path.insert(0, "scripts"); from tilekit import tile
sensor = sys.argv[1]; want = set(sys.argv[2:])
cat = json.load(open("data/catalog.src.json"))
cli = Client.open("https://planetarycomputer.microsoft.com/api/stac/v1", modifier=pc.sign_inplace)
CFG = {
  "s2": dict(coll="sentinel-2-l2a", dt="2025-01-01/2026-11-30", cc=20, n=14, res=10, bands=["B04", "B03", "B02"], qa="SCL", suffix="2026",
             q={}),
  "landsat": dict(coll="landsat-c2-l2", dt="1987-01-01/1994-12-31", cc=40, n=14, res=30, bands=["red", "green", "blue"], qa="qa_pixel", suffix="1990",
                  q={"platform": {"in": ["landsat-5"]}}, years=(1980, 1998)),
  "landsat7": dict(coll="landsat-c2-l2", dt="1999-07-01/2003-05-30", cc=40, n=14, res=30, bands=["red", "green", "blue"], qa="qa_pixel", suffix="2001",
                   q={"platform": {"in": ["landsat-7"]}}, years=(1999, 2005)),
}[sensor]
KIND = "s2" if sensor == "s2" else "landsat"; YEARS = CFG.get("years", (0, 9999))   # a city has one layer per sensor era
import os   # cloudy cities (Medan) need a looser cloud filter and more scenes to fill every pixel
CFG["dt"] = os.environ.get("OLDMAP_DT", CFG["dt"]); CFG["cc"] = int(os.environ.get("OLDMAP_CC", CFG["cc"])); CFG["n"] = int(os.environ.get("OLDMAP_N", CFG["n"]))
to3857 = Transformer.from_crs(4326, 3857, always_xy=True)

def refl(it, a):
    if sensor == "s2":
        off = -1000 if float(it.properties.get("s2:processing_baseline", "0")) >= 4 else 0
        return (a.astype(np.float32) + off) / 10000
    return a.astype(np.float32) * 0.0000275 - 0.2

def bad_mask(q):
    if sensor == "s2": return np.isin(q, [0, 1, 3, 8, 9, 10])
    q = q.astype(np.uint16)  # fill, dilated cloud, cloud, shadow
    return (q & 1).astype(bool) | ((q >> 1) & 1).astype(bool) | ((q >> 3) & 1).astype(bool) | ((q >> 4) & 1).astype(bool) | (q == 0)

for C in cat["cities"]:
    if want and C["id"] not in want: continue
    lid = next((L["id"] for L in cat["layers"] if L["city"] == C["id"] and L["kind"] == KIND and YEARS[0] <= L["year"] <= YEARS[1]), None)
    if not lid: print("no", sensor, "layer for", C["id"]); continue
    x0, y0 = to3857.transform(C["bbox"][0], C["bbox"][1]); x1, y1 = to3857.transform(C["bbox"][2], C["bbox"][3])
    r = CFG["res"]; W, H = int((x1 - x0) / r), int((y1 - y0) / r); T = from_origin(x0, y1, r, r)
    items = list(cli.search(collections=[CFG["coll"]], bbox=C["bbox"], datetime=CFG["dt"],
                            query={"eo:cloud_cover": {"lt": CFG["cc"]}, **CFG["q"]}).items())
    from shapely.geometry import shape, box
    city_box = box(*C["bbox"])   # keep scenes whose footprint covers most of the city, not ones that only graze its edge
    cover = float(os.environ.get("OLDMAP_COVER", 0.5))   # lower it when the city straddles two tiles (Ambon)
    items = [i for i in items if shape(i.geometry).intersection(city_box).area > cover * city_box.area]
    items = sorted(items, key=lambda i: i.properties["eo:cloud_cover"])[:CFG["n"]]
    def read(it):
        out = []
        for b in CFG["bands"] + [CFG["qa"]]:
            with rasterio.open(it.assets[b].href) as src, WarpedVRT(src, crs="EPSG:3857", transform=T, width=W, height=H,
                    resampling=Resampling.nearest if b == CFG["qa"] else Resampling.bilinear, nodata=0) as v:
                out.append(v.read(1))
        q = out[-1]; bad = binary_dilation(bad_mask(q) | (out[0] == 0), iterations=2)
        rgb = np.stack([np.where(bad, np.nan, refl(it, a)) for a in out[:3]])
        return it, rgb, 1 - bad.mean()
    stack = []
    with ThreadPoolExecutor(6) as ex:
        for it, rgb, ok in ex.map(read, items):
            print(lid, it.id, it.datetime.date(), round(it.properties["eo:cloud_cover"], 1), "clear", round(ok, 2), flush=True)
            if ok > 0.05: stack.append(rgb)
    S = np.stack(stack); med = np.nanmedian(S, axis=0)
    valid = np.isfinite(med).all(0)
    v = np.clip(np.nan_to_num(med, nan=0) / 0.30, 0, 1) ** 0.62
    lum = v.mean(0, keepdims=True); v = np.clip(lum + (v - lum) * 1.18, 0, 1)
    arr = np.concatenate([(v * 255).astype(np.uint8), (valid * 255).astype(np.uint8)[None]])
    tif = f"data/work/{lid}_3857.tif"
    with rasterio.open(tif, "w", driver="GTiff", width=W, height=H, count=4, dtype="uint8", crs="EPSG:3857", transform=T,
                       photometric="RGB", alpha="YES", compress="deflate", tiled=True) as d:
        d.write(arr)
    info = tile(tif, lid, "UPPER", levels=5); info["scenes"] = len(stack); info["valid"] = round(float(valid.mean()), 3)
    info["dates"] = sorted({str(i.datetime.date()) for i in items})
    json.dump(info, open(f"data/work/{lid}.meta.json", "w")); print(json.dumps(info), flush=True)
