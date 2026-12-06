"""geogrid.py <tif> lon0 lat0 lon1 lat1 step out.jpg : crop a 3857 composite to a lon/lat window and draw a labelled lon/lat grid (for picking GCPs)"""
import sys, numpy as np, rasterio
from rasterio.warp import reproject, Resampling
from rasterio.transform import from_bounds
from PIL import Image, ImageDraw
tif, lon0, lat0, lon1, lat1, step, out = sys.argv[1], *map(float, sys.argv[2:7]), sys.argv[7]
W = 1000; H = int(W * (lat1 - lat0) / (lon1 - lon0))
T = from_bounds(lon0, lat0, lon1, lat1, W, H); dst = np.zeros((3, H, W), np.uint8)
with rasterio.open(tif) as s:
    reproject(s.read([1, 2, 3]), dst, src_transform=s.transform, src_crs=s.crs, dst_transform=T, dst_crs="EPSG:4326", resampling=Resampling.bilinear)
im = Image.fromarray(dst.transpose(1, 2, 0)); d = ImageDraw.Draw(im)
import math
k = math.ceil(lon0 / step) * step
while k < lon1:
    x = (k - lon0) / (lon1 - lon0) * W; d.line([(x, 0), (x, H)], fill=(255, 255, 0)); d.text((x + 2, 2), f"{k:.3f}", fill=(255, 255, 0)); k += step
k = math.ceil(lat0 / step) * step
while k < lat1:
    y = (lat1 - k) / (lat1 - lat0) * H; d.line([(0, y), (W, y)], fill=(255, 255, 0)); d.text((2, y + 2), f"{k:.3f}", fill=(255, 255, 0)); k += step
im.save(out, quality=90)
