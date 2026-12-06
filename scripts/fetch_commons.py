"""Download the Wikimedia Commons sheets that GEOAI georeferenced itself (kind "local" with a .gcp.json).
Pixel coordinates in data/iiif/<layer>.gcp.json refer to the image size fetched here. -> data/iiif/<layer>.jpg"""
import json, os, sys, time, urllib.parse, urllib.request
UA = {"User-Agent": "oldmap.geoai.id georeference build (https://oldmap.geoai.id)"}
WIDTH = {"sby-1905": 3840, "sby-1929": 3840, "sby-1943": 3840, "mks-1903": None,
         "mdn-1913": 3840, "mdn-1945": 3840, "plb-1915": 3840, "pdg-1894": None, "mdo-1943": None,
         "amb-1914": None, "bjm-1916": None, "dps-1963": None, "kpg-1912": None}   # Commons serves thumbs up to 3840 px; None = original file
meta = json.load(open("data/commons/meta.json")); only = set(sys.argv[1:])
def get(u):
    for k in range(5):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=180).read()
        except Exception as e: err = e; time.sleep(5 * 2 ** k)   # Commons answers 429 under load
    raise RuntimeError(f"{u}: {err}")
for lid, w in WIDTH.items():
    if only and lid not in only: continue
    out = f"data/iiif/{lid}.jpg"
    if os.path.exists(out) and not os.path.islink(out): print("have", lid); continue
    q = {"action": "query", "titles": meta[lid]["title"], "prop": "imageinfo", "iiprop": "url|size", "format": "json"}
    if w: q["iiurlwidth"] = w
    info = next(iter(json.loads(get("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(q)))["query"]["pages"].values()))["imageinfo"][0]
    url = info.get("thumburl") if w else info["url"]
    if os.path.islink(out): os.remove(out)
    open(out, "wb").write(get(url)); print("ok", lid, url, flush=True)
