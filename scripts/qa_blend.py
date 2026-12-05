"""QA: blend each old map over its city's Sentinel-2 composite (50 %), side by side with the S2 alone. -> data/qa/<layer>.jpg"""
import json, os, sys, numpy as np, rasterio
from rasterio.warp import reproject, Resampling
from PIL import Image
os.makedirs("data/qa", exist_ok=True)
cat = json.load(open("data/catalog.src.json")); only = set(sys.argv[1:])
for L in cat["layers"]:
    if L["kind"] not in ("allmaps", "local") or (only and L["id"] not in only): continue
    base = next(x["id"] for x in cat["layers"] if x["city"] == L["city"] and x["kind"] == "s2")
    if not os.path.exists(f"data/work/{base}_3857.tif"): print("no base", L["id"]); continue
    with rasterio.open(f"data/work/{L['id']}_3857.tif") as o:
        b = o.bounds
    with rasterio.open(f"data/work/{base}_3857.tif") as s:
        win = rasterio.windows.from_bounds(max(b.left, s.bounds.left), max(b.bottom, s.bounds.bottom), min(b.right, s.bounds.right), min(b.top, s.bounds.top), s.transform).round_offsets().round_lengths()
        S = s.read([1, 2, 3], window=win); T = s.window_transform(win)
    O = np.zeros((4, *S.shape[1:]), np.uint8)
    with rasterio.open(f"data/work/{L['id']}_3857.tif") as o:
        reproject(o.read(), O, src_transform=o.transform, src_crs=o.crs, dst_transform=T, dst_crs="EPSG:3857", resampling=Resampling.bilinear)
    a = O[3:4] / 255 * 0.55
    B = (S * (1 - a) + O[:3] * a).astype(np.uint8)
    im = np.concatenate([B, S], axis=2).transpose(1, 2, 0)
    pil = Image.fromarray(im); pil.thumbnail((2400, 1400)); pil.save(f"data/qa/{L['id']}.jpg", quality=85); print("ok", L["id"], im.shape)
