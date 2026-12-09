"""Full-resolution copy of an IIIF scan for reading small symbols (scripts/extract_landuse.py). The tiles and the control
points keep using the capped download of fetch_src.py; pixel coordinates there times 1/scale give pixels here.
  python3 scripts/fetch_full.py <layer>  -> data/iiif/<layer>.full.jpg"""
import io, json, sys, time, urllib.request
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
UA = {"User-Agent": "oldmap.geoai.id georeference build (https://oldmap.geoai.id)"}
lid = sys.argv[1]; L = {l["id"]: l for l in json.load(open("data/catalog.src.json"))["layers"]}[lid]; base = L["src"]["iiif"].rstrip("/")

def get(u):
    for k in range(5):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=180).read()
        except Exception as e: err = e; time.sleep(3 * 2 ** k)
    raise RuntimeError(f"{u}: {err}")

info = json.loads(get(base + "/info.json")); W, H = info["width"], info["height"]; T = 2048
im = Image.new("RGB", (W, H), (255, 255, 255))
for y in range(0, H, T):
    for x in range(0, W, T):
        w, h = min(T, W - x), min(T, H - y)
        im.paste(Image.open(io.BytesIO(get(f"{base}/{x},{y},{w},{h}/{w},/0/default.jpg"))).convert("RGB"), (x, y)); time.sleep(0.3)
    print("row", y, flush=True)
im.save(f"data/iiif/{lid}.full.jpg", quality=92); print("ok", lid, W, H)
