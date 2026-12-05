# Peta Lama (oldmap.geoai.id)

Storymap untuk membandingkan peta lama dengan citra satelit sekarang, dengan garis geser (swipe) atau mode tumpuk.
Kota yang tersedia: Jakarta (Batavia 1682, 1733, 1866, sekitar 1880, 1940), Bandung (1946, sekitar 1950), Semarang
(1909, 1914), Yogyakarta (1903), dan Surakarta (1946). Setiap kota juga punya citra Landsat 5 sekitar 1990 dan
Sentinel-2 2025 sampai 2026.

Situs ini Cloudflare Worker dengan static assets. Semua tile adalah file WEBP statis di `public/tiles/<lapisan>/{z}/{x}/{y}.webp`.
`src/worker.js` hanya berjalan untuk permintaan yang tidak cocok dengan file mana pun, dan membalas tile di luar
cakupan peta dengan tile transparan.

## Sumber

Hanya peta berstatus domain publik. Titik kontrol diambil dari anotasi georeferensi Allmaps, kecuali Cronenberg 1866
yang diikat GEOAI dengan 4 titik (lihat `geoai-marketing/videos/batavia-jakarta`). Peta Bodleian (CC BY-NC) dan peta
Indonesia setelah 1950 tidak dipakai karena lisensinya. Daftar lengkap ada di `data/catalog.src.json`.

## Membangun ulang

```bash
python3 scripts/allmaps_scan.py && python3 scripts/allmaps_meta.py   # mencari kandidat peta di Allmaps
python3 scripts/fetch_iiif.py                                         # unduh gambar IIIF dan anotasi
python3 scripts/warp_tiles.py                                         # georeferensi, tile WEBP, PMTiles
python3 scripts/sat_composite.py s2 && python3 scripts/sat_composite.py landsat
python3 scripts/qa_blend.py                                           # cek kecocokan di data/qa
python3 scripts/export_xyz.py && python3 scripts/build_catalog.py     # ke public/
npx wrangler deploy
```

Cerita per kota ada di `data/stories.src.json`. Setelah mengubahnya, jalankan `scripts/build_catalog.py` lagi.

## Ketelitian

Selisih rata-rata titik kontrol (transformasi afin): Jakarta 1940 2 m, 1866 12 m, 1733 24 m, 1880 82 m; Bandung 1946
9 m dan 1950 11 m; Yogyakarta 1903 18 m; Semarang 1909 53 m; Surakarta 1946 220 m. Peta 1682 dan Semarang 1914 hanya punya 3 titik, jadi
selisihnya tidak dapat dihitung. Peta 1682 dan 1733 adalah gambar perspektif, jadi hanya cocok secara kasar.
