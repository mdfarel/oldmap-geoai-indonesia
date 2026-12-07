# Peta Lama (oldmap.geoai.id)

Storymap untuk membandingkan peta lama dengan citra satelit sekarang, dengan garis geser (swipe) atau mode tumpuk.
Kota yang tersedia: Jakarta (Batavia 1682, 1733, 1866, sekitar 1880, 1940), Bandung (1946, sekitar 1950), Semarang
(1909, 1914), Yogyakarta (sekitar 1830, 1903, 1925, 1945), Surakarta (sekitar 1884, 1946), Surabaya (sekitar 1905, 1929, 1943),
Makassar (1814, 1903, 1916, 1938), Medan (1913, 1945), Palembang (sekitar 1820, diukur 1914 sampai 1915, 1945), Padang (1894, 1915),
Manado (1922, 1943), Ambon (1718, 1823, 1914, 1944), Banjarmasin (1893, 1916), Pontianak (1887, 1889, 1934), Denpasar (1923, 1963),
dan Kupang (1912, 1926). Setiap kota juga punya citra Landsat 5 sekitar 1990 (Denpasar sekitar 1995, karena arsip Landsat 5 untuk
Bali baru lengkap mulai 1995), Landsat 7 sekitar 2001 (pertengahan 1999 sampai Mei 2003, sebelum Scan Line Corrector rusak), dan
Sentinel-2 2025 sampai 2026.

Situs ini Cloudflare Worker dengan static assets. Semua tile adalah file WEBP statis di `public/tiles/<lapisan>/{z}/{x}/{y}.webp`.
`src/worker.js` hanya berjalan untuk permintaan yang tidak cocok dengan file mana pun, dan membalas tile di luar
cakupan peta dengan tile transparan.

## Sumber

Hanya peta berstatus domain publik atau CC0, dengan satu pengecualian: peta Sekutu Medan 1945 dari KITLV Leiden
berlisensi CC BY 4.0 dan dikreditkan di situs. Titik kontrol diambil dari anotasi georeferensi Allmaps, kecuali
Cronenberg 1866 serta lembar Surabaya, Makassar, Medan, Palembang, Padang, Manado, Ambon, Banjarmasin, Denpasar, dan Kupang 1912 dari Wikimedia Commons, yang diikat GEOAI sendiri
(`data/iiif/<lapisan>.gcp.json`, berisi titik kontrol, poligon yang dipakai, dan bagian yang dipotong). Lembar Commons
diunduh dengan `scripts/fetch_commons.py`; koordinat piksel di file `.gcp.json` mengacu ke ukuran gambar yang diunduh
skrip tersebut (Commons hanya menyajikan gambar selebar paling banyak 3840 piksel). Peta Bodleian (CC BY-NC) dan peta
Indonesia setelah 1950 tidak dipakai karena lisensinya. Peta laut Inggris Denpasar 1963 tetap dipakai karena hak cipta
mahkota (Crown copyright) atas karya terbitan pemerintah Inggris berakhir 50 tahun setelah terbit. Daftar lengkap ada di `data/catalog.src.json`.

Gelombang Desember 2026 menambah 18 peta dari Nationaal Archief, Universitaire Bibliotheken Leiden, Rijksmuseum, dan
Australian National University. Gambarnya diunduh langsung dari layanan IIIF atau file
pemiliknya dengan `scripts/fetch_src.py` (kunci `src` di katalog, sisi terpanjang paling banyak 9000 piksel), lalu diikat
GEOAI sendiri. `scripts/osmkit.py` membantu menyusun titik kontrol: garis OpenStreetMap per kota (`fetch`), grid lintang
dan bujur (`grid`), grid piksel pada pindaian (`pix`), selisih per titik (`fit`), dan pemeriksaan hasil di atas garis OSM
(`qa`). Padang 1828 dan Manado 1877 ditolak karena tidak bisa diikat dengan jujur, dan denah Denpasar yang dikatalogkan
sekitar 1930 ditahan karena ejaannya menunjukkan terbitan setelah 1947.


## Masuk dan tawaran peta

Pengunjung baru masuk dengan email dan kode 6 angka (Cloudflare Email Sending dari `noreply@oldmap.geoai.id`). Data
disimpan di D1 `oldmap` (skema di `migrations/`): tabel `visitors` untuk pengunjung dan `contributions` untuk isian
formulir "Kirim peta". Setiap tawaran peta juga dikirim ke `email@geoai.id`. Secret `SECRET` dipakai untuk kode dan
tanda masuk; untuk `wrangler dev`, isi di `.dev.vars`.

```bash
npx wrangler d1 execute oldmap --remote --command "SELECT email, visits, datetime(last_seen/1000,'unixepoch') FROM visitors ORDER BY last_seen DESC"
```

## Membangun ulang

```bash
python3 scripts/allmaps_scan.py && python3 scripts/allmaps_meta.py   # mencari kandidat peta di Allmaps
python3 scripts/fetch_iiif.py                                         # unduh gambar IIIF dan anotasi
python3 scripts/fetch_commons.py                                      # unduh lembar Wikimedia Commons
python3 scripts/fetch_src.py                                          # unduh pindaian arsip (IIIF atau file langsung)
python3 scripts/warp_tiles.py                                         # georeferensi, tile WEBP, PMTiles
python3 scripts/sat_composite.py s2 && python3 scripts/sat_composite.py landsat && python3 scripts/sat_composite.py landsat7
python3 scripts/qa_blend.py                                           # cek kecocokan di data/qa
python3 scripts/export_xyz.py && python3 scripts/build_catalog.py     # ke public/
python3 scripts/build_pages.py                                         # halaman kota, sitemap, llms.txt
npx wrangler deploy
```

Rentang tanggal bisa diganti dengan `OLDMAP_DT`, misalnya `OLDMAP_DT=1995-01-01/1996-12-31` untuk Denpasar.
Kota yang sering berawan seperti Medan butuh filter awan lebih longgar dan lebih banyak scene agar semua piksel
terisi, misalnya `OLDMAP_CC=60 OLDMAP_N=30 python3 scripts/sat_composite.py s2 medan`.

Cerita per kota ada di `data/stories.src.json`. Setelah mengubahnya, jalankan `scripts/build_catalog.py` lalu `scripts/build_pages.py` lagi.

`scripts/build_pages.py` membuat halaman statis `public/kota/<kota>/` berisi cerita lengkap, sumber, tanya jawab, dan data terstruktur
(schema.org), lalu `sitemap.xml`, `robots.txt`, `llms.txt`, dan `llms-full.txt`, sehingga mesin pencari dan mesin jawaban AI bisa membaca
isinya tanpa menjalankan JavaScript. Gambar pratinjau per kota ada di `public/assets/og/`.

## Ketelitian

Selisih rata-rata titik kontrol (transformasi afin): Jakarta 1940 2 m, 1866 12 m, 1733 24 m, 1880 82 m; Bandung 1946
9 m dan 1950 11 m; Yogyakarta 1903 18 m; Semarang 1909 53 m; Surakarta 1946 220 m; Surabaya 1905 35 m, 1929 105 m,
1943 122 m; Makassar 1903 48 m; Medan 1913 55 m dan 1945 55 m; Palembang 1915 18 m; Padang 1894 46 m; Manado 1943 860 m; Ambon 1914 132 m; Banjarmasin 1916 94 m; Pontianak 1889 3 m; Denpasar 1963 23 m; Kupang 1912 kurang dari 1 m dan 1926 5 m. Lembar Manado berskala 1:200.000 dan disusun dari peta sketsa Belanda. Garis lintang dan bujur yang tercetak menggeser lembar sekitar 1,5 km ke barat, jadi lembar ini diikat ke pulau dan pantai. Banjarmasin 1916 adalah peta sketsa; bagian barat dayanya (Basirih sampai Mantuil) bisa meleset sampai sekitar 700 m. Denpasar 1963 diikat ke empat titik potong garis lintang dan bujur, jadi angka 23 m hanya mengukur kecocokan grid; selisih pantai terhadap OpenStreetMap sekitar 50 sampai 150 m. Kupang 1912 juga diikat ke grid lalu digeser sekitar 400 m; selisihnya terhadap OpenStreetMap sekitar 30 m. Lembar Kupang 1926 ditempel di kain dalam enam panel, dan celah antarpanel dibuat transparan (`CUTS` di `scripts/warp_tiles.py`). Peta 1682 dan Semarang 1914 hanya punya 3 titik, jadi selisihnya tidak dapat dihitung.
Peta 1682 dan 1733 adalah gambar perspektif, jadi hanya cocok secara kasar.
Peta gelombang Desember 2026: Yogyakarta sekitar 1830 26 m, 1925 8 m, 1945 7 m; Surakarta sekitar 1884 28 m; Makassar 1814 8 m,
1916 9 m, 1938 9 m; Palembang sekitar 1820 43 m, 1945 10 m; Padang 1915 4 m; Manado 1922 5 m; Ambon 1718 34 m, 1823 33 m,
1944 7 m; Banjarmasin 1893 40 m; Pontianak 1887 18 m, 1934 11 m; Denpasar 1923 25 m. Yogyakarta 1830 menggambar wilayah timur
Kali Code terlalu sempit (Pakualaman bergeser sekitar 450 m). Ambon 1718 adalah denah bergambar yang tepinya meleset 100 sampai
250 m. Palembang 1820 hanya ditampilkan untuk kawasan keraton, karena di luarnya jarak pada peta mengecil.

GDAL 3.12 memakai homografi untuk 4 titik atau lebih walaupun diminta orde 1. Lembar yang diikat GEOAI sendiri
memakai `"method": "polynomial"` agar transformasinya benar-benar afin. Lapisan lama tidak diubah karena sudah lolos
pemeriksaan visual.

## Lisensi

Kode di repo ini memakai lisensi MIT (lihat `LICENSE`). Peta lama berstatus domain publik dan tetap dikreditkan ke
lembaga pemiliknya, kecuali peta Medan 1945 (CC BY 4.0, KITLV Leiden). Citra Sentinel-2 mengikuti ketentuan data terbuka Copernicus, dan Landsat berstatus domain publik
(USGS). MapLibre GL JS (`public/vendor`) memakai BSD-3-Clause dan font EB Garamond (`public/fonts`) memakai SIL Open Font
License, masing-masing dengan file lisensinya sendiri.
