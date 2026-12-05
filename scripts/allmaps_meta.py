"""For city-scale candidates: fetch Allmaps annotation + IIIF manifest metadata (title, date, rights); save thumbnails.
-> data/allmaps/meta.json, data/allmaps/thumb/<id>.jpg"""
import json, urllib.request, os, re, time
C = [v for v in json.load(open("data/allmaps/candidates.json")) if v["w_km"] < 60 and v["h_km"] < 60]
os.makedirs("data/allmaps/thumb", exist_ok=True)
def get(url, raw=False):
    for k in range(3):
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "geo-research-bot/1.0", "Accept": "application/json"}), timeout=60).read()
            return r if raw else json.loads(r)
        except Exception as e:
            err = e; time.sleep(2)
    print("fail", url[:100], err); return None
def txt(v):
    if v is None: return ""
    if isinstance(v, str): return re.sub("<[^>]+>", "", v)
    if isinstance(v, dict):
        if "@value" in v: return txt(v["@value"])
        return " / ".join(txt(x) for x in v.values())
    if isinstance(v, list): return " ; ".join(txt(x) for x in v)
    return str(v)
out = []
for v in C:
    a = get(f"https://annotations.allmaps.org/maps/{v['id']}")
    man = None
    try: man = a["target"]["source"]["partOf"][0]["partOf"][0]["id"]
    except Exception:
        try: man = a["target"]["source"]["partOf"][0]["partOf"][0]["@id"]
        except Exception: pass
    meta = {}
    if man:
        m = get(man)
        if m:
            meta["title"] = txt(m.get("label"))[:200]
            for it in m.get("metadata", []): meta[txt(it.get("label"))[:40]] = txt(it.get("value"))[:200]
            meta["rights"] = txt(m.get("rights") or m.get("license") or m.get("requiredStatement") or m.get("attribution"))[:200]
    v.update({"manifest": man, "meta": meta, "annotation": a})
    t = get(v["image"].rstrip("/") + "/full/600,/0/default.jpg", raw=True)
    if t: open(f"data/allmaps/thumb/{v['id']}.jpg", "wb").write(t)
    print(v["id"], v["cities"][0], v["w_km"], "|", meta.get("title", "")[:70], "|", {k: x for k, x in meta.items() if re.search("date|datum|jaar|year|period|rights|licen", k, re.I)}, flush=True)
    out.append(v)
json.dump(out, open("data/allmaps/meta.json", "w"), indent=1)
