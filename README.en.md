# Peta Lama (oldmap.geoai.id)

[Bahasa Indonesia](README.md)

Peta Lama ("old maps") is an open web map that lays historical maps of Indonesian cities over today's satellite
imagery. It holds 44 public-domain maps of 16 cities, from Batavia (Jakarta) in 1682 to Denpasar in 1963, each
georeferenced so it can be compared with Landsat imagery from about 1990 and 2001 and with recent Sentinel-2 imagery,
using a swipe line or an overlay. Each city has a short illustrated story, a source list with the holding archive and
licence of every sheet, and the fit error of every map. For four sheets, land cover (stone and timber buildings,
kampung, water, rice fields, swamp, coconut groves) has been read off the printed map into GIS polygons.

Live site: https://oldmap.geoai.id. Owner and maintainer: PT GEOAI Indonesia, Jakarta.

## Purpose

Most digitised colonial-era maps of Indonesia sit in Dutch, British, French and American archives, often in
coordinate systems that are local or unknown. Peta Lama brings them back to the places they describe, in Indonesian,
so that teachers, students, heritage officers, urban planners and residents can see how their city grew, which
coastline was reclaimed, and which old street pattern still survives. The project supports UN SDG 11.4 (protect
the world's cultural heritage), 11.3 (inclusive urban planning) and 4.7 (education for cultural diversity).

## Architecture

- Static site served by a Cloudflare Worker with static assets (`wrangler.jsonc`). Everything in `public/` is a file:
  HTML pages, `assets/app.js` and `assets/app.css`, the catalogue in `public/data/`, and map tiles as WEBP files in
  `public/tiles/<layer>/{z}/{x}/{y}.webp`. No database is needed to view the maps.
- Map rendering with MapLibre GL JS (BSD-3-Clause, vendored in `public/vendor/`). The basemap and street labels come
  from OpenFreeMap (OpenStreetMap data). The font is EB Garamond (SIL Open Font License).
- `src/worker.js` runs only for requests that match no file: it answers missing tiles outside a map's footprint with a
  transparent tile, and serves `/api/*` for the email sign-in and the "Kirim peta" (offer a map) form.
- Cloudflare D1 database `oldmap` (schema in `migrations/`): `visitors` (signed-in visitors), `codes` (hashed one-time
  sign-in codes), `sends` (rate limit by IP, kept 24 hours) and `contributions` (map offers). A daily cron trigger
  deletes visitor rows with no visit for 24 months. See the privacy policy at https://oldmap.geoai.id/privasi/.
- `src/hub.js` is an authenticated endpoint used by GEOAI's back office to pull map offers and to erase a person's data
  on request. It is disabled unless the `HUB_TOKEN` secret is set.
- The processing pipeline is Python with GDAL (`scripts/`), described below. It runs offline and writes into `public/`.

The site has no platform lock-in: the contents of `public/` can be served by any static web server. Without the Worker
the maps still work; only sign-in and the offer form need it.

## Running it yourself

Requirements: Node.js 20+ for the site; for the pipeline, Python 3.10+ with GDAL (osgeo), rasterio, NumPy, Pillow,
pmtiles and planetary-computer.

```bash
npm install -g wrangler                 # or use npx
echo 'SECRET=any-long-random-string' > .dev.vars
npx wrangler d1 migrations apply oldmap --local
npx wrangler dev                        # http://localhost:8787
```

Without a `send_email` binding the code email cannot go out locally; read the code from the `codes` table instead, or
sign in once against a deployed copy. The tiles, catalogue and city pages in `public/` can also be served by any
static server, for example `python3 -m http.server -d public`, but the sign-in sheet needs the Worker.

To deploy to your own Cloudflare account, change the route and D1 `database_id` in `wrangler.jsonc`, create the
database, set `SECRET` with `npx wrangler secret put SECRET`, and run `npx wrangler deploy`.

## Rebuilding the maps

```bash
python3 scripts/allmaps_scan.py && python3 scripts/allmaps_meta.py   # find candidate maps on Allmaps
python3 scripts/fetch_iiif.py                                         # download IIIF images and annotations
python3 scripts/fetch_commons.py                                      # download Wikimedia Commons sheets
python3 scripts/fetch_src.py                                          # download archive scans (IIIF or direct)
python3 scripts/warp_tiles.py                                         # georeference, WEBP tiles, PMTiles
python3 scripts/sat_composite.py s2 && python3 scripts/sat_composite.py landsat && python3 scripts/sat_composite.py landsat7
python3 scripts/qa_blend.py                                           # visual fit check in data/qa
python3 scripts/export_xyz.py && python3 scripts/build_catalog.py     # write to public/
python3 scripts/build_pages.py                                        # city pages, sitemap, llms.txt
```

Satellite composites are cloud-free per-pixel medians from Microsoft Planetary Computer (Sentinel-2 L2A, Landsat 5 TM
and Landsat 7 ETM+ Collection 2). City stories live in `data/stories.src.json`; run `build_catalog.py` and
`build_pages.py` after editing them.

## Georeferencing method

Each sheet is placed with a Helmert transform in Web Mercator (shift, rotation, one scale), so the sheet keeps its
shape. An affine transform is used only when a sheet has at least 6 control points, the leave-one-out error drops by
at least 20%, and the two axis scales differ by at most 8%. Rules are in `scripts/georef.py`. Per-sheet errors are
listed in `README.md` (section Ketelitian), in `public/data/catalog.json`, and on the site.

## Data dictionary

### `data/catalog.src.json`

An object with `cities` and `layers`.

`cities[]`

| Field | Type | Meaning |
|---|---|---|
| `id` | string | City key, used in URLs (`/kota/<id>/`) |
| `name` | string | Current name |
| `old` | string | Colonial-era spelling, if different |
| `center` | [lon, lat] | Initial map centre, WGS 84 |
| `zoom` | number | Initial zoom |
| `bbox` | [west, south, east, north] | City extent, WGS 84 |

`layers[]`, one per map sheet or satellite composite

| Field | Type | Meaning |
|---|---|---|
| `id` | string | Layer key, `<city code>-<year>`, also the tile folder name |
| `city` | string | City `id` |
| `year` | integer | Year of the map or imagery |
| `circa` | boolean | True when the year is approximate |
| `kind` | string | `allmaps` (control points from Allmaps), `local` (tied by GEOAI, see `.gcp.json`), `s2` (Sentinel-2), `landsat` |
| `allmaps` | string | Allmaps map id, for `kind: allmaps` |
| `src` | string | Direct image or IIIF URL used by `scripts/fetch_src.py` |
| `title` | string | Original title of the map |
| `creator` | string | Maker and publisher |
| `holder` | string | Archive or library that holds the original |
| `link` | URL | Catalogue page of the original |
| `rights` | string | Copyright status (Indonesian), for example "Domain publik" |
| `note` | string | Description and known accuracy limits (Indonesian) |
| `short` | string | Short label for the timeline |
| `fit` | string | Forces a transform (`affine`); otherwise chosen by `scripts/georef.py` |

`public/data/catalog.json` is built from this file and adds `bounds`, `minzoom`, `maxzoom`, the number of control
points `gcp`, the transform used `fit`, and the errors in metres: `rmse_m` (mean), `max_m` (largest) and `loo_m`
(leave-one-out), plus a `faq` list.

### `data/iiif/<layer>.gcp.json`

Control points for sheets tied by GEOAI.

| Field | Type | Meaning |
|---|---|---|
| `file` | string | The image the pixel coordinates refer to, and its source |
| `note` | string | How the sheet was tied, which points were used, and known distortions |
| `gcp[]` | list | Control points: `name` (the feature, for example a bridge or crossroads), `px` ([x, y] pixel in the image, origin top left) and `lonlat` ([lon, lat], WGS 84) |
| `keep` | list of polygons | Map area to show, in pixels; everything outside is transparent |
| `cut` | list of polygons | Areas removed from the sheet, such as insets, legends or cloth seams, in pixels |
| `method` | string | Legacy hint; the transform is chosen by `scripts/georef.py` |
| `check` | list | Extra points used only to check the fit |

`<layer>.size.json` gives the pixel width `W`, height `H` and `scale` of the downloaded image, so the points can be
reused with a copy of a different size.

### `data/extract/<layer>/`

Land cover read off the printed map by `scripts/extract_landuse.py`.

- `<class>.geojson`: polygons in WGS 84, with properties `kelas` (class key) and `luas_m2` (area in square metres).
- `summary.json`: `layer`, `fit`, `rmse_m`, `m_per_px`, and per class its `label`, polygon count `poligon` and area
  `luas_ha` in hectares.

Classes include `bangunan_batu` (stone buildings), `bangunan_kayu` (timber and bamboo buildings), `blok_pertokoan`
(dense shop blocks), `kampung`, `perairan` (sea, rivers, canals), `sawah` (rice fields), `rawa` (swamp),
`lahan_basah` (wetland symbols) and `kebun_kelapa` (coconut groves). The site serves one merged file per sheet in `public/data/extract/<layer>.geojson`.

## Downloading the data

All data is in this repository: clone it or download the ZIP from GitHub. On the live site, the files are at
predictable URLs, for example `https://oldmap.geoai.id/data/catalog.json`,
`https://oldmap.geoai.id/data/extract/pdg-1915.geojson` and the XYZ tiles
`https://oldmap.geoai.id/tiles/jkt-1866/{z}/{x}/{y}.webp`. Control points for sheets from Allmaps can also be opened in
the Allmaps viewer through the links on each city page.

## Licences

- Code: MIT License, (c) 2026 PT GEOAI Indonesia (`LICENSE`).
- Data made by GEOAI (control points, land cover, catalogue, 1866 coastline): CC0 1.0. City story text: CC BY 4.0.
  See `LICENSE-DATA`.
- The old maps keep their own status, listed per sheet: all public domain except Medan 1945 (KITLV Leiden, CC BY 4.0).
  Sentinel-2 follows the Copernicus open data terms; Landsat is public domain (USGS).
- MapLibre GL JS: BSD-3-Clause. EB Garamond: SIL Open Font License.

## Privacy and contact

Visitors sign in with an email address and a one-time code. What is stored, for how long, and how to ask for deletion
is set out at https://oldmap.geoai.id/privasi/. Questions, corrections and data requests: farel@geoai.id.
