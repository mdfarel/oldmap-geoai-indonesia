"""Download each Allmaps-referenced IIIF image (longest side <= 9000 px, tiled requests when the server caps size)
and its georeference annotation. -> data/iiif/<layer>.jpg, data/iiif/<layer>.json"""
import json, os, sys, io, urllib.request, time, math
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"}
os.makedirs("data/iiif", exist_ok=True)
cat = json.load(open("data/catalog.src.json"))
only = set(sys.argv[1:])
def get(u, js=False):
    for k in range(4):
        try:
            r = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=120).read()
            return json.loads(r) if js else r
        except Exception as e:
            err = e; time.sleep(3 + 4 * k)
    raise RuntimeError(f"{u}: {err}")
for L in cat["layers"]:
    if L["kind"] != "allmaps" or (only and L["id"] not in only): continue
    out = f"data/iiif/{L['id']}.jpg"
    ann = get(f"https://annotations.allmaps.org/maps/{L['allmaps']}", js=True)
    json.dump(ann, open(f"data/iiif/{L['id']}.json", "w"))
    if os.path.exists(out): print("have", L["id"]); continue
    src = ann["target"]["source"]; base = (src.get("id") or src.get("@id")).rstrip("/")
    info = get(base + "/info.json", js=True)
    W, H = info["width"], info["height"]
    s = min(1.0, 9000 / max(W, H)); tw, th = int(W * s), int(H * s)
    canvas = Image.new("RGB", (tw, th), (255, 255, 255))
    # tiled requests of 2048 output px, region in full-res coordinates
    T = 2048
    for ty in range(0, th, T):
        for tx in range(0, tw, T):
            rx, ry = int(tx / s), int(ty / s); rw = min(W - rx, int(math.ceil(T / s))); rh = min(H - ry, int(math.ceil(T / s)))
            ow = min(T, tw - tx); 
            url = f"{base}/{rx},{ry},{rw},{rh}/{ow},/0/default.jpg"
            im = Image.open(io.BytesIO(get(url))).convert("RGB")
            canvas.paste(im, (tx, ty))
    canvas.save(out, quality=92)
    json.dump({"W": W, "H": H, "scale": s}, open(f"data/iiif/{L['id']}.size.json", "w"))
    print("ok", L["id"], W, H, "->", tw, th, flush=True)
