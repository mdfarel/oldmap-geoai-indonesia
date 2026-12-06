"""Georeference each old map (GCP polynomial order 1, as in its Allmaps annotation), mask it, warp to EPSG:3857,
cut WEBP raster tiles and pack as PMTiles. -> tiles/<layer>.pmtiles, data/work/<layer>.meta.json"""
import json, os, re, sys, sqlite3
import numpy as np
from PIL import Image, ImageDraw
from osgeo import gdal, osr
from pmtiles.convert import mbtiles_to_pmtiles
gdal.UseExceptions(); Image.MAX_IMAGE_PIXELS = None
cat = json.load(open("data/catalog.src.json"))
only = set(sys.argv[1:])
# parts of a sheet that are not at their true place (insets, legends), in source pixels
CUTS = {"jkt-1880": [[(4500, 5100), (6420, 5100), (6420, 7280), (4500, 7280)],   # inset of Meester Cornelis
                     [(5420, 2300), (6430, 2300), (6430, 3130), (5420, 3130)]],  # legend
        # cloth seams between the six mounted panels of the 1926 Timor sheet
        "kpg-1926": [[(826, 0), (856, 0), (856, 2994), (826, 2994)], [(1654, 0), (1681, 0), (1681, 2994), (1654, 2994)],
                     [(0, 1492), (2504, 1492), (2504, 1518), (0, 1518)]]}

def spec(L):
    img = f"data/iiif/{L['id']}.jpg"
    if L["kind"] == "allmaps":
        a = json.load(open(f"data/iiif/{L['id']}.json"))
        g = [(*f["properties"]["resourceCoords"], *f["geometry"]["coordinates"]) for f in a["body"]["features"]]
        pts = re.search(r'points="([^"]+)"', a["target"]["selector"]["value"]).group(1)
        poly = [tuple(map(float, p.split(","))) for p in pts.split()]
        k = json.load(open(f"data/iiif/{L['id']}.size.json"))["scale"]   # image may be downsampled from the IIIF full size
        g = [(px * k, py * k, lon, lat) for px, py, lon, lat in g]; poly = [(x * k, y * k) for x, y in poly]
        return img, g, [poly], CUTS.get(L['id'], []), (["METHOD=GCP_POLYNOMIAL"] if L.get("method") == "polynomial" else None)
    # own georeference (jkt-1866 Cronenberg, Commons sheets): GCPs, keep polygon(s) and cut polygon(s) in the .gcp.json
    j = json.load(open(f"data/iiif/{L['id']}.gcp.json"))
    g = [(*p["px"], *p["lonlat"]) for p in j["gcp"]]
    keep = j.get("keep", [[(285, 515), (4590, 515), (4590, 10950), (285, 10950)]])
    cut = j.get("cut", [[(3420, 500), (4600, 500), (4600, 3000), (3420, 3000)]])
    # GDAL 3.12 picks a homography for 4+ GCPs even with order 1; sheets that set "method": "polynomial" get a true affine fit
    meth = ["METHOD=GCP_POLYNOMIAL"] if j.get("method") == "polynomial" else None
    return img, g, [[tuple(q) for q in k] for k in keep], [[tuple(q) for q in c] for c in cut], meth

for L in cat["layers"]:
    if L["kind"] not in ("allmaps", "local") or (only and L["id"] not in only): continue
    lid = L["id"]; img, gcps, keep, cut, meth = spec(L)
    im = Image.open(img).convert("RGB")
    # crop to the keep polygons so the tile extent follows the map, not the whole sheet (Admiralty plans sit on big sheets)
    xs = [x for k in keep for x, _ in k]; ys = [y for k in keep for _, y in k]
    ox, oy = max(0, int(min(xs))), max(0, int(min(ys))); im = im.crop((ox, oy, min(im.width, int(max(xs)) + 1), min(im.height, int(max(ys)) + 1)))
    keep = [[(x - ox, y - oy) for x, y in k] for k in keep]; cut = [[(x - ox, y - oy) for x, y in c] for c in cut]
    gcps = [(px - ox, py - oy, lon, lat) for px, py, lon, lat in gcps]; W, H = im.size
    m = Image.new("L", (W, H), 0); d = ImageDraw.Draw(m)
    for p in keep: d.polygon(p, fill=255)
    for p in cut: d.polygon(p, fill=0)
    arr = np.dstack([np.asarray(im), np.asarray(m)])
    mem = gdal.GetDriverByName("MEM").Create("", W, H, 4, gdal.GDT_Byte)
    for i in range(4): mem.GetRasterBand(i + 1).WriteArray(arr[..., i])
    for i, ci in enumerate([gdal.GCI_RedBand, gdal.GCI_GreenBand, gdal.GCI_BlueBand, gdal.GCI_AlphaBand]): mem.GetRasterBand(i + 1).SetColorInterpretation(ci)
    srs = osr.SpatialReference(); srs.ImportFromEPSG(4326); srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    mem.SetGCPs([gdal.GCP(lon, lat, 0, px, py) for px, py, lon, lat in gcps], srs)
    # residuals of the order-1 fit, in metres
    P = np.array([[px, py, 1] for px, py, _, _ in gcps]); G = np.array([[lon, lat] for _, _, lon, lat in gcps])
    A, *_ = np.linalg.lstsq(P, G, rcond=None); r = (P @ A - G) * [111320 * np.cos(np.radians(G[:, 1].mean())), 110574]
    res = np.hypot(*r.T)
    tif = f"data/work/{lid}_3857.tif"
    gdal.Warp(tif, mem, dstSRS="EPSG:3857", polynomialOrder=1, resampleAlg="lanczos", srcAlpha=True, dstAlpha=True,
              creationOptions=["COMPRESS=DEFLATE", "TILED=YES", "BIGTIFF=IF_SAFER"], multithread=True, transformerOptions=meth)
    mb = f"data/work/{lid}.mbtiles"
    if os.path.exists(mb): os.remove(mb)
    gdal.Translate(mb, tif, format="MBTILES", creationOptions=["TILE_FORMAT=WEBP", "QUALITY=80", "ZOOM_LEVEL_STRATEGY=AUTO", "RESAMPLING=CUBIC"])
    ds = gdal.Open(mb, gdal.GA_Update)
    ov = [2 ** k for k in range(1, 7)]
    ds.BuildOverviews("AVERAGE", ov); ds = None
    con = sqlite3.connect(mb); meta = dict(con.execute("select name, value from metadata").fetchall())
    zs = con.execute("select min(zoom_level), max(zoom_level), count(*) from tiles").fetchone(); con.close()
    out = f"tiles/{lid}.pmtiles"
    mbtiles_to_pmtiles(mb, out, zs[1])
    info = {"id": lid, "bounds": [float(v) for v in meta["bounds"].split(",")], "minzoom": zs[0], "maxzoom": zs[1],
            "tiles": zs[2], "gcp": len(gcps), "rmse_m": round(float(np.sqrt((res ** 2).mean())), 1), "max_m": round(float(res.max()), 1),
            "bytes": os.path.getsize(out)}
    json.dump(info, open(f"data/work/{lid}.meta.json", "w"))
    print(json.dumps(info), flush=True)
