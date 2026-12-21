"""public/data/catalog.json + public/index.html -> crawlable pages for search and AI engines.

Run after build_catalog.py. Writes:
  public/index.html            home: head tags, JSON-LD, and the Jakarta story pre-rendered (the app shows Jakarta first)
  public/kota/<id>/index.html  one page per city with its full story, sources, FAQ and links to the other cities
  public/sitemap.xml, public/robots.txt, public/llms.txt, public/llms-full.txt
  public/data/catalog.json     gains a "faq" list, which the app shows under every city
The markup mirrors renderCity() in public/assets/app.js, so what a crawler reads is what a reader sees.
Idempotent: the generated parts of index.html sit between <!--seo-->, <!--h1--> and <!--story--> markers.
"""
import html, json, os, re, time

ROOT = os.path.join(os.path.dirname(__file__), "..")
PUB = os.path.join(ROOT, "public")
SITE = "https://oldmap.geoai.id"
REPO = "https://github.com/mdfarel/oldmap-geoai-indonesia"
TODAY = time.strftime("%Y-%m-%d")
BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"]

cat = json.load(open(os.path.join(PUB, "data", "catalog.json")))
byId = {L["id"]: L for L in cat["layers"]}
cities = cat["cities"]
e = lambda s: html.escape(str(s if s is not None else ""), quote=True)
sat = lambda L: L["kind"] in ("s2", "landsat")
old_maps = [L for L in cat["layers"] if not sat(L)]
layers_of = lambda C: sorted([L for L in cat["layers"] if L["city"] == C["id"]], key=lambda L: L["year"])
year_label = lambda L: ("sekitar " if L.get("circa") else "") + str(L["year"])
month_year = lambda d: BULAN[int(d[5:7]) - 1] + " " + d[:4]
def name_old(C): return C["name"] + (" (" + C["old"] + ")" if C.get("old") and C["old"] != C["name"] else "")
def span(C):
    ls = layers_of(C); return str(ls[0]["year"]), str(ls[-1]["year"])
def join_id(xs):
    xs = list(xs); return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + (", dan " if len(xs) > 2 else " dan ") + xs[-1]
def clip(s, n=158):
    s = " ".join(s.split()); return s if len(s) <= n else s[: s.rfind(" ", 0, n - 1)].rstrip(",.;") + "."

# ---------- FAQ: shown under every city by the app, and as FAQPage JSON-LD on the home page ----------
measured = sorted(round(L["rmse_m"]) for L in old_maps)
holders = sorted({re.sub(r" \(.*\)$", "", L["holder"]) for L in old_maps})
city_list = ", ".join(name_old(C) for C in cities[:-1]) + ", dan " + name_old(cities[-1])
FAQ = [
    ["Apa itu Peta Lama?",
     "Peta Lama adalah peta web dari GEOAI untuk membandingkan peta kuno kota-kota Indonesia dengan citra satelit sekarang. "
     "Ada " + str(len(old_maps)) + " peta lama dari " + str(min(L["year"] for L in old_maps)) + " sampai " + str(max(L["year"] for L in old_maps)) +
     " untuk " + str(len(cities)) + " kota, ditambah citra Landsat sekitar 1990 dan 2001 serta Sentinel-2 terbaru. Setiap peta sudah digeoreferensi, "
     "jadi bisa digeser atau ditumpuk tepat di atas lokasinya hari ini."],
    ["Kota apa saja yang tersedia?", "Saat ini ada " + str(len(cities)) + " kota: " + city_list + "."],
    ["Dari mana peta-peta lama ini berasal?",
     "Semua peta lama diambil dari koleksi digital perpustakaan dan arsip, antara lain " + ", ".join(holders[:-1]) + ", dan " + holders[-1] +
     ". Pemilik, judul asli, dan tautan ke setiap lembar tercantum di bagian sumber pada halaman tiap kota."],
    ["Seberapa tepat posisi peta lama di atas citra satelit?",
     "Peta hasil ukur abad ke-19 dan ke-20 umumnya cocok dalam hitungan meter sampai puluhan meter. Dari peta yang diikat dengan lebih dari tiga titik, "
     "selisih rata-ratanya berkisar " + str(measured[0]) + " sampai " + str(measured[-1]) + " m. Peta abad ke-17 dan ke-18 lebih mirip gambar, "
     "sehingga hanya cocok secara kasar. Selisih setiap peta tercantum di daftar sumbernya."],
    ["Bolehkah peta ini dipakai ulang?",
     "Peta lama yang dipakai berstatus domain publik, kecuali peta Medan 1945 dari KITLV yang berlisensi CC BY 4.0. Citra Sentinel-2 mengikuti "
     "ketentuan data terbuka Copernicus, dan Landsat berstatus domain publik. Kode aplikasinya terbuka dengan lisensi MIT."],
    ["Bagaimana cara menambahkan peta lama?",
     "Pakai tombol Kirim peta di bagian bawah panel kiri. Ceritakan peta, foto udara, atau dokumen kota yang Anda punya, dan tim GEOAI akan menghubungi Anda."],
]
cat["faq"] = FAQ
json.dump(cat, open(os.path.join(PUB, "data", "catalog.json"), "w"), ensure_ascii=False, separators=(",", ":"))

# ---------- story markup, same classes as renderCity() ----------
def accuracy(L):
    if sat(L): return ""
    who = "Diikat GEOAI" if L["kind"] == "local" or L.get("own_gcp") else "Titik kontrol dari Allmaps"
    return who + ", " + str(L["gcp"]) + " titik, selisih rata-rata " + str(round(L["rmse_m"])) + " m (terbesar " + str(round(L["max_m"])) + " m)."
def sources_html(C):
    out = []
    for L in layers_of(C):
        when = (month_year(L["dates"][0]) + " sampai " + month_year(L["dates"][-1]) + ", " + str(len(L["dates"])) + " tanggal perekaman.") if sat(L) else ""
        acc = accuracy(L)
        out.append('<li><div class="y">' + str(L["year"]) + '</div><div><p class="t"><a href="' + e(L["link"]) + '" target="_blank" rel="noopener">' + e(L["title"]) + "</a></p>" +
                   "<p>" + e(L["creator"]) + ". " + e(L["holder"]) + ". " + e(L["rights"]) + ".</p>" +
                   "<p>" + e(L["note"]) + (" " + e(when) if when else "") + "</p>" +
                   ("<p>" + e(acc) + (' <a href="' + e(L["georef"]) + '" target="_blank" rel="noopener">Lihat titik kontrol</a>' if L.get("georef") else "") + "</p>" if acc else "") +
                   "</div></li>")
    return '<section class="block"><h3>Sumber peta dan citra</h3><ul class="src">' + "".join(out) + "</ul></section>"
METHOD = ('<section class="block"><h3>Cara peta ini disusun</h3>'
          "<p>Peta lama diambil dari koleksi digital perpustakaan dan arsip melalui IIIF, dan kami hanya memakai yang berstatus domain publik. "
          "Titik kontrolnya berasal dari anotasi georeferensi di Allmaps. Peta yang belum dianotasi di sana, seperti Cronenberg 1866 dan peta laut Admiralty, kami ikat sendiri. "
          "Setiap peta ditempatkan dengan transformasi Helmert: digeser, diputar, dan diskalakan seragam, sehingga bentuk lembar aslinya tidak ikut tertarik. Transformasi afin hanya kami pakai bila titik kontrolnya cukup banyak dan uji silang menunjukkan kertasnya memang menyusut tidak merata. Bagian yang jauh dari titik kontrol tetap bisa sedikit bergeser.</p>"
          "<p>Citra sekitar 1990 (untuk Denpasar sekitar 1995) adalah median piksel bebas awan Landsat 5 TM, citra sekitar 2001 dari Landsat 7 ETM+ sebelum Mei 2003 (keduanya USGS Collection 2), dan citra terbaru adalah median piksel bebas awan "
          "Sentinel-2 L2A, keduanya diambil dari Microsoft Planetary Computer. Peta dasar dan nama jalan dari OpenFreeMap, berbasis data © kontributor OpenStreetMap dan OpenMapTiles.</p></section>")
def faq_html():
    return ('<section class="block faq"><h3>Tanya jawab</h3>' +
            "".join("<h4>" + e(q) + "</h4><p>" + e(a) + "</p>" for q, a in FAQ) + "</section>")
def cities_html(cur):
    return ('<section class="block"><h3>Kota lain di Peta Lama</h3><ul class="towns">' +
            "".join('<li><a href="/kota/' + C["id"] + '/" data-city="' + C["id"] + '"' + (' aria-current="page"' if C["id"] == cur else "") + ">" + e(C["name"]) +
                    "</a> <span>" + "&nbsp;sampai&nbsp;".join(span(C)) + "</span></li>" for C in cities) + "</ul></section>")
def story_html(C):
    h = '<p class="lede">' + e(C["lede"]) + "</p>" + ('<p class="guide">' + e(C["guide"]) + "</p>" if C.get("guide") else "")
    for i, ch in enumerate(C["story"]):
        A, B = byId[ch["a"]], byId[ch["b"]]
        h += ('<section class="ch" data-i="' + str(i) + '" tabindex="0"><p class="eyebrow">' + e(year_label(A)) + " dan " + e(year_label(B)) + "</p>" +
              "<h2>" + e(ch["title"]) + "</h2>" + "".join("<p>" + e(p) + "</p>" for p in ch["body"]) +
              ('<p class="key"><i></i>Garis pantai 1866, digambar ulang GEOAI dari peta Cronenberg</p>' if ch.get("overlay") == "coast1866" else "") + "</section>")
    return (h + sources_html(C) + METHOD + faq_html() + cities_html(C["id"]) +
            '<p class="foot">Disusun oleh <a href="https://geoai.id" target="_blank" rel="noopener">GEOAI</a>, Desember 2026. <a href="/privasi/">Kebijakan privasi</a>.</p><div class="spacer"></div>')

# ---------- structured data ----------
ORG = {"@type": "Organization", "@id": "https://geoai.id/#org", "name": "GEOAI", "alternateName": "GEOAI Indonesia", "url": "https://geoai.id",
       "logo": SITE + "/assets/apple-touch-icon.png"}
WEBSITE = {"@type": "WebSite", "@id": SITE + "/#site", "name": "Peta Lama", "alternateName": ["Peta Lama GEOAI", "Old Maps of Indonesia"],
           "url": SITE + "/", "inLanguage": "id", "publisher": {"@id": ORG["@id"]},
           "description": "Peta kuno kota-kota Indonesia yang sudah digeoreferensi, dibandingkan dengan citra satelit Landsat dan Sentinel-2."}
LICENSE = {"Domain publik": "https://creativecommons.org/publicdomain/mark/1.0/", "CC0": "https://creativecommons.org/publicdomain/zero/1.0/",
           "CC BY 4.0": "https://creativecommons.org/licenses/by/4.0/",
           "Data terbuka Copernicus": "https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice"}
def place(C):
    b = C["bbox"]
    p = {"@type": "City", "name": C["name"], "containedInPlace": {"@type": "Country", "name": "Indonesia"},
         "geo": {"@type": "GeoShape", "box": f"{b[1]} {b[0]} {b[3]} {b[2]}"}}
    if C.get("old") and C["old"] != C["name"]: p["alternateName"] = C["old"]
    return p
ORGWORD = re.compile(r"Dienst|Bureau|Inrichting|Admiral|Hydro|Army|Service|Kantor|Dinas|Topogra|Survey|NASA|ESA|Departe|Gouvern|Copernicus|Bataljon|Office|Allied", re.I)
def layer_ld(L, C):
    d = {"name": L["title"] + (" (" + C["name"] + ")" if sat(L) else ""), "url": L["link"], "spatialCoverage": place(C),
         "isAccessibleForFree": True, "license": LICENSE.get(L["rights"], LICENSE["Domain publik"]), "description": clip(L["note"], 300),
         "creator": {"@type": "Organization" if sat(L) or ORGWORD.search(L["creator"]) else "Person", "name": L["creator"].split(",")[0]},
         "provider": {"@type": "Organization", "name": re.sub(r" \(.*\)$", "", L["holder"])}}
    if sat(L): d.update({"@type": "Dataset", "temporalCoverage": L["dates"][0] + "/" + L["dates"][-1]})
    else: d.update({"@type": "Map", "dateCreated": str(L["year"]), "temporalCoverage": str(L["year"])})
    return d
def city_ld(C, url, title, desc, img):
    a, z = span(C)
    return {"@context": "https://schema.org", "@graph": [
        ORG, WEBSITE,
        {"@type": "WebPage", "@id": url + "#page", "url": url, "name": title, "description": desc, "inLanguage": "id",
         "isPartOf": {"@id": WEBSITE["@id"]}, "about": place(C), "primaryImageOfPage": {"@type": "ImageObject", "url": img, "width": 1200, "height": 630},
         "dateModified": TODAY, "publisher": {"@id": ORG["@id"]},
         "mainEntity": {"@type": "ItemList", "name": "Peta lama dan citra satelit " + C["name"] + " " + a + " sampai " + z,
                        "itemListElement": [{"@type": "ListItem", "position": i + 1, "item": layer_ld(L, C)} for i, L in enumerate(layers_of(C))]}},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Peta Lama", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": C["name"], "item": url}]}]}
def home_ld(title, desc):
    return {"@context": "https://schema.org", "@graph": [
        ORG, WEBSITE,
        {"@type": "WebApplication", "@id": SITE + "/#app", "name": "Peta Lama", "url": SITE + "/", "applicationCategory": "ReferenceApplication",
         "operatingSystem": "Web", "inLanguage": "id", "isAccessibleForFree": True, "offers": {"@type": "Offer", "price": "0", "priceCurrency": "IDR"},
         "description": desc, "publisher": {"@id": ORG["@id"]}, "codeRepository": REPO, "screenshot": SITE + "/assets/og.jpg"},
        {"@type": "CollectionPage", "@id": SITE + "/#page", "url": SITE + "/", "name": title, "description": desc, "inLanguage": "id",
         "isPartOf": {"@id": WEBSITE["@id"]}, "dateModified": TODAY,
         "mainEntity": {"@type": "ItemList", "name": "Kota di Peta Lama", "itemListElement": [
             {"@type": "ListItem", "position": i + 1, "url": SITE + "/kota/" + C["id"] + "/", "name": "Peta lama " + name_old(C)} for i, C in enumerate(cities)]}},
        {"@type": "FAQPage", "@id": SITE + "/#faq", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in FAQ]}]}

# ---------- head tags ----------
def head(title, desc, url, img, img_alt, ld):
    t = [f"<title>{e(title)}</title>",
         f'<meta name="description" content="{e(desc)}">',
         f'<link rel="canonical" href="{url}">',
         '<meta name="robots" content="index, follow, max-image-preview:large, max-snippet:-1">',
         '<meta property="og:type" content="website">', '<meta property="og:site_name" content="Peta Lama GEOAI">',
         '<meta property="og:locale" content="id_ID">',
         f'<meta property="og:title" content="{e(title)}">', f'<meta property="og:description" content="{e(desc)}">',
         f'<meta property="og:url" content="{url}">', f'<meta property="og:image" content="{img}">',
         '<meta property="og:image:width" content="1200">', '<meta property="og:image:height" content="630">',
         f'<meta property="og:image:alt" content="{e(img_alt)}">',
         '<meta name="twitter:card" content="summary_large_image">', f'<meta name="twitter:title" content="{e(title)}">',
         f'<meta name="twitter:description" content="{e(desc)}">', f'<meta name="twitter:image" content="{img}">',
         '<link rel="alternate" type="text/markdown" title="Ringkasan untuk mesin AI" href="/llms.txt">',
         '<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/") + "</script>"]
    return "<!--seo-->\n" + "\n".join(t) + "\n<!--/seo-->"
def og_img(cid):
    f = os.path.join(PUB, "assets", "og", cid + ".jpg")
    return SITE + "/assets/og/" + cid + ".jpg?v=" + cat["version"] if os.path.exists(f) else SITE + "/assets/og.jpg?v=2"
def city_title(C):
    a, z = span(C); return "Peta Lama " + name_old(C) + " " + a + " sampai " + z + " | GEOAI"
def city_desc(C):
    a, z = span(C); old = [L for L in layers_of(C) if not sat(L)]
    return clip("Bandingkan peta kuno " + name_old(C) + " " + join_id(year_label(L) for L in old) + " dengan citra satelit sekarang. " + C["lede"])

tpl = open(os.path.join(PUB, "index.html")).read()
# app.js and app.css are cached for an hour; the catalogue version in the link makes every build fetch fresh ones
tpl = re.sub(r'(/assets/app\.(?:css|js))(?:\?v=\d+)?"', lambda m: f'{m.group(1)}?v={cat["version"]}"', tpl)
def fill(doc, seo, h1, story):
    doc = re.sub(r"<!--seo-->.*?<!--/seo-->", lambda m: seo, doc, flags=re.S)
    doc = re.sub(r"<!--h1-->.*?<!--/h1-->", lambda m: "<!--h1-->" + e(h1) + "<!--/h1-->", doc, flags=re.S)
    return re.sub(r"<!--story-->.*?<!--/story-->", lambda m: "<!--story-->" + story + "<!--/story-->", doc, flags=re.S)

first = min(L["year"] for L in old_maps)
home_title = "Peta Lama: peta kuno " + str(len(cities)) + " kota Indonesia, " + str(first) + " sampai sekarang | GEOAI"
home_desc = clip("Bandingkan peta kuno zaman VOC dan Hindia Belanda untuk " + str(len(cities)) + " kota, dari Batavia " + str(first) +
                 " sampai Kupang, dengan citra satelit sekarang. Peta domain publik yang sudah digeoreferensi, disusun GEOAI.", 160)
open(os.path.join(PUB, "index.html"), "w").write(fill(tpl,
    head(home_title, home_desc, SITE + "/", SITE + "/assets/og.jpg?v=2", "Peta Batavia 1866 di samping citra satelit Jakarta 2026", home_ld(home_title, home_desc)),
    "Peta Lama: peta kuno kota-kota Indonesia dan citra satelit", story_html(cities[0])))
for C in cities:
    url = SITE + "/kota/" + C["id"] + "/"; title = city_title(C); desc = city_desc(C); img = og_img(C["id"]); a, z = span(C)
    d = os.path.join(PUB, "kota", C["id"]); os.makedirs(d, exist_ok=True)
    open(os.path.join(d, "index.html"), "w").write(fill(tpl,
        head(title, desc, url, img, "Peta lama " + name_old(C) + " di samping citra satelit", city_ld(C, url, title, desc, img)),
        "Peta lama " + name_old(C) + ", " + a + " sampai " + z, story_html(C)))

# ---------- sitemap, robots, llms.txt ----------
urls = [(SITE + "/", SITE + "/assets/og.jpg", "1.0")] + [(SITE + "/kota/" + C["id"] + "/", og_img(C["id"]).split("?")[0], "0.8") for C in cities]
open(os.path.join(PUB, "sitemap.xml"), "w").write(
    '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">\n' +
    "".join(f"  <url><loc>{u}</loc><lastmod>{TODAY}</lastmod><priority>{p}</priority><image:image><image:loc>{i}</image:loc></image:image></url>\n" for u, i, p in urls) +
    "</urlset>\n")
open(os.path.join(PUB, "robots.txt"), "w").write(
    "# Peta Lama (oldmap.geoai.id). Search engines and AI answer engines are welcome to read and cite every page.\n"
    "User-agent: *\nAllow: /\nDisallow: /api/\n\nSitemap: " + SITE + "/sitemap.xml\n")

def city_line(C):
    a, z = span(C); old = [L for L in layers_of(C) if not sat(L)]
    return f"- [{name_old(C)}]({SITE}/kota/{C['id']}/): peta {join_id(year_label(L) for L in old)}, citra satelit sampai {z}. {clip(C['lede'], 220)}"
intro = ("> Peta Lama adalah peta web gratis dari GEOAI (geoai.id) untuk membandingkan peta kuno kota-kota Indonesia, dari zaman VOC sampai Hindia Belanda "
         "dan awal kemerdekaan, dengan citra satelit Landsat sekitar 1990 dan 2001 serta Sentinel-2 terbaru. Ada " + str(len(old_maps)) + " peta lama (" + str(first) + " sampai " +
         str(max(L["year"] for L in old_maps)) + ") untuk " + str(len(cities)) + " kota. Setiap peta sudah digeoreferensi, ditampilkan dengan penggeser dua sisi, "
         "dan disertai cerita singkat per periode serta sumber arsipnya.\n\n"
         "In English: Peta Lama (Old Maps of Indonesia) is a free web map by GEOAI that overlays georeferenced public-domain colonial maps of " + str(len(cities)) +
         " Indonesian cities, including Batavia (Jakarta) from 1682, on Landsat and Sentinel-2 imagery with a swipe comparison. Text is in Indonesian.\n")
llms = ["# Peta Lama (GEOAI)", "", intro,
        "## Kota", ""] + [city_line(C) for C in cities] + [
        "", "## Tanya jawab", ""] + [f"- **{q}** {a}" for q, a in FAQ] + [
        "", "## Rujukan", "",
        f"- [Teks lengkap semua kota]({SITE}/llms-full.txt): cerita, sumber, dan ketelitian setiap peta",
        f"- [Katalog data (JSON)]({SITE}/data/catalog.json): judul, pembuat, pemilik, lisensi, batas wilayah, dan galat setiap lapisan",
        f"- [Kode sumber]({REPO}): lisensi MIT",
        "- [GEOAI](https://geoai.id): perusahaan geospasial Indonesia yang menyusun Peta Lama", ""]
open(os.path.join(PUB, "llms.txt"), "w").write("\n".join(llms))
full = ["# Peta Lama (GEOAI): teks lengkap", "", intro]
for C in cities:
    a, z = span(C)
    full += [f"## {name_old(C)}, {a} sampai {z}", "", f"Halaman: {SITE}/kota/{C['id']}/", "", C["lede"], ""]
    for ch in C["story"]:
        full += [f"### {year_label(byId[ch['a']])} dan {year_label(byId[ch['b']])}: {ch['title']}", ""] + [p + "\n" for p in ch["body"]]
    full += ["### Sumber", ""]
    for L in layers_of(C):
        acc = accuracy(L)
        full.append(f"- {year_label(L)}: [{L['title']}]({L['link']}). {L['creator']}. {L['holder']}. {L['rights']}. {L['note']}" + (" " + acc if acc else ""))
    full.append("")
full += ["## Metode", "", re.sub(r"<[^>]+>", " ", METHOD).replace("Cara peta ini disusun", "").strip().replace("  ", " "), ""]
open(os.path.join(PUB, "llms-full.txt"), "w").write("\n".join(full))
print("pages:", 1 + len(cities), "faq:", len(FAQ), "sitemap urls:", len(urls))
