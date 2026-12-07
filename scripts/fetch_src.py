"""Download the archive scans that GEOAI georeferences itself straight from the holder (kind "local" with a "src" in
data/catalog.src.json): {"iiif": <IIIF image service>} is fetched in 2048 px tiles, {"file": <url>} as one file.
The longest side is capped at 9000 px; pixel coordinates in data/iiif/<layer>.gcp.json refer to this download.
-> data/iiif/<layer>.jpg, data/iiif/<layer>.size.json"""
import io, json, math, os, sys, time, urllib.request
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
UA = {"User-Agent": "oldmap.geoai.id georeference build (https://oldmap.geoai.id)"}
MAX = 9000
cat = json.load(open("data/catalog.src.json")); only = set(sys.argv[1:])

def get(u, js=False):
    for k in range(5):
        try:
            r = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=180).read()
            return json.loads(r) if js else r
        except Exception as e:
            err = e; time.sleep(3 * 2 ** k)
    raise RuntimeError(f"{u}: {err}")

for L in cat["layers"]:
    src = L.get("src")
    if L["kind"] != "local" or not src or (only and L["id"] not in only): continue
    out = f"data/iiif/{L['id']}.jpg"
    if os.path.exists(out): print("have", L["id"]); continue
    if "iiif" in src:
        base = src["iiif"].rstrip("/")
        info = get(base + "/info.json", js=True); W, H = info["width"], info["height"]
        s = min(1.0, MAX / max(W, H)); tw, th = round(W * s), round(H * s)
        im = Image.new("RGB", (tw, th), (255, 255, 255)); T = 2048
        for ty in range(0, th, T):
            for tx in range(0, tw, T):
                rx, ry = int(tx / s), int(ty / s)
                rw, rh = min(W - rx, math.ceil(T / s)), min(H - ry, math.ceil(T / s)); ow = min(T, tw - tx)
                im.paste(Image.open(io.BytesIO(get(f"{base}/{rx},{ry},{rw},{rh}/{ow},/0/default.jpg"))).convert("RGB"), (tx, ty))
                time.sleep(0.3)
    else:
        im = Image.open(io.BytesIO(get(src["file"]))).convert("RGB"); W, H = im.size
        s = min(1.0, MAX / max(W, H))
        if s < 1: im = im.resize((round(W * s), round(H * s)), Image.LANCZOS)
    im.save(out, quality=92)
    json.dump({"W": W, "H": H, "scale": s}, open(f"data/iiif/{L['id']}.size.json", "w"))
    print("ok", L["id"], W, H, "->", *im.size, flush=True)
