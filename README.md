# Peta Lama (oldmap.geoai.id)

[English](README.en.md)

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
tanda masuk; untuk `wrangler dev`, isi di `.dev.vars`. Cron harian (`triggers` di `wrangler.jsonc`) menghapus baris `visitors` yang tidak
berkunjung selama 24 bulan, sesuai kebijakan privasi di `public/privasi/`.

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

Setiap peta ditempatkan dengan transformasi Helmert di Web Mercator (geser, putar, satu skala), sehingga bentuk lembar
tidak berubah. Transformasi afin hanya dipakai bila lembar punya sedikitnya 6 titik kontrol, selisih uji silang
(leave-one-out) turun sedikitnya 20%, dan beda skala kedua sumbunya paling banyak 8%. Homografi dan polinomial orde
lebih tinggi tidak dipakai, karena dengan titik sesedikit ini hasilnya melenceng jauh di luar titik kontrol. Aturannya
ada di `scripts/georef.py`, dan `scripts/warp_tiles.py` memberi GDAL geotransform yang sudah jadi, bukan titik kontrol.
Denpasar 1963 dipaksa afin (`"fit": "affine"` di katalog) karena keempat titiknya adalah titik potong grid.

| Lapisan | Titik | Transformasi | Selisih rata-rata | Terbesar | Uji silang |
|---|---|---|---|---|---|
| Jakarta 1682 | 6 | Helmert | 116 m | 155 m | 174 m |
| Jakarta 1733 | 5 | Helmert | 27 m | 37 m | 49 m |
| Jakarta 1866 | 19 | Helmert | 19 m | 33 m | 22 m |
| Jakarta sekitar 1880 | 20 | Helmert | 44 m | 133 m | 49 m |
| Jakarta 1940 | 9 | afin | 2 m | 4 m | 4 m |
| Bandung 1946 | 10 | afin | 9 m | 13 m | 13 m |
| Bandung sekitar 1950 | 18 | afin | 11 m | 21 m | 13 m |
| Semarang 1909 | 17 | Helmert | 18 m | 36 m | 20 m |
| Semarang 1914 | 17 | Helmert | 12 m | 22 m | 14 m |
| Yogyakarta 1903 | 55 | Helmert | 18 m | 67 m | 19 m |
| Yogyakarta sekitar 1830 | 12 | Helmert | 30 m | 69 m | 38 m |
| Yogyakarta 1925 | 19 | afin | 8 m | 16 m | 10 m |
| Yogyakarta 1945 | 17 | afin | 7 m | 15 m | 9 m |
| Surakarta 1946 | 16 | Helmert | 226 m | 617 m | 252 m |
| Surakarta sekitar 1884 | 13 | afin | 28 m | 41 m | 37 m |
| Surabaya sekitar 1905 | 16 | Helmert | 21 m | 31 m | 26 m |
| Surabaya 1929 | 20 | afin | 34 m | 55 m | 41 m |
| Surabaya 1943 | 20 | Helmert | 42 m | 80 m | 46 m |
| Makassar 1903 | 11 | Helmert | 85 m | 176 m | 100 m |
| Makassar 1814 | 12 | Helmert | 10 m | 18 m | 13 m |
| Makassar 1916 | 18 | Helmert | 12 m | 36 m | 13 m |
| Makassar 1938 | 17 | Helmert | 12 m | 29 m | 14 m |
| Medan 1913 | 18 | Helmert | 8 m | 13 m | 9 m |
| Medan 1945 | 16 | Helmert | 14 m | 31 m | 16 m |
| Palembang 1915 | 17 | afin | 14 m | 25 m | 18 m |
| Palembang sekitar 1820 | 8 | Helmert | 21 m | 32 m | 31 m |
| Palembang 1945 | 11 | afin | 10 m | 16 m | 14 m |
| Padang 1894 | 17 | Helmert | 39 m | 78 m | 44 m |
| Padang 1915 | 14 | afin | 4 m | 9 m | 6 m |
| Manado 1943 | 20 | Helmert | 1059 m | 2898 m | 1244 m |
| Manado 1922 | 19 | afin | 5 m | 9 m | 6 m |
| Ambon 1914 | 12 | Helmert | 170 m | 303 m | 222 m |
| Ambon 1718 | 11 | Helmert | 39 m | 66 m | 52 m |
| Ambon 1823 | 8 | Helmert | 35 m | 62 m | 49 m |
| Ambon 1944 | 14 | afin | 7 m | 12 m | 9 m |
| Banjarmasin 1916 | 13 | Helmert | 31 m | 59 m | 37 m |
| Banjarmasin 1893 | 16 | Helmert | 48 m | 82 m | 58 m |
| Pontianak 1889 | 6 | afin | 3 m | 4 m | 8 m |
| Pontianak 1887 | 12 | afin | 16 m | 29 m | 22 m |
| Pontianak 1934 | 11 | afin | 11 m | 23 m | 17 m |
| Denpasar 1963 | 4 | afin | 23 m | 23 m | 93 m |
| Denpasar 1923 | 16 | Helmert | 31 m | 56 m | 36 m |
| Kupang 1912 | 4 | Helmert | 3 m | 3 m | 5 m |
| Kupang 1926 | 9 | afin | 5 m | 7 m | 7 m |

Selisih rata-rata adalah RMSE titik kontrol terhadap transformasi yang dipakai. Uji silang adalah RMSE bila tiap titik
dikeluarkan bergiliran lalu diprediksi dari titik lain, jadi lebih jujur untuk lembar yang titiknya sedikit.

Lembar yang selisihnya besar karena petanya sendiri: Manado 1943 berskala 1:200.000 dan disusun dari peta sketsa (grid
tercetaknya menggeser lembar sekitar 1,5 km, jadi diikat ke pulau dan pantai). Ambon 1914 dan Makassar 1903 adalah peta
laut dari survei lama yang tidak konsisten di dalam. Surakarta 1946 skematis. Jakarta 1682 dan 1733 serta Ambon 1718
adalah peta bergambar tanpa skala seragam. Banjarmasin 1916 adalah sketsa: pusat kota cocok 20 sampai 40 m, Mantuil dan
Banua Anyar bisa meleset 300 sampai 400 m. Palembang sekitar 1820 hanya ditampilkan untuk kawasan keraton. Yogyakarta
sekitar 1830 menggambar wilayah timur Kali Code terlalu sempit (Pakualaman bergeser sekitar 450 m). Denpasar 1963 dan
Kupang 1912 diikat ke grid tercetak lalu digeser ke fitur darat; selisihnya terhadap OpenStreetMap sekitar 50 sampai
150 m dan 30 m. Medan 1913 dan Palembang 1915 adalah gabungan beberapa panel cetak, jadi tiap sambungan bisa bergeser
10 sampai 20 m. Lembar Kupang 1926 ditempel di kain dalam enam panel, dan celah antarpanel dibuat transparan (`CUTS` di
`scripts/warp_tiles.py`).

## Tutupan lahan dari peta lama

`scripts/extract_landuse.py <lapisan>` membaca warna cetak datar pada legenda (bangunan batu, bangunan kayu, blok
pertokoan, tegalan, perairan), menjadikannya poligon, dan membawanya ke koordinat bumi dengan transformasi yang sama
dengan ubinnya. Hasilnya ada di `data/extract/<lapisan>/` sebagai GeoJSON per kelas dan `summary.json`. Kelas yang
digambar dengan simbol dibaca lewat `SYMBOLS`: simbolnya dicari (pohon kelapa dengan pencocokan templat, lahan basah
sebagai garis putus pendek), lalu kerapatannya dihaluskan menjadi zona. Simbol sekecil itu butuh pindaian yang tajam: bila `data/iiif/<lapis>.full.jpg` ada (`scripts/fetch_full.py`, resolusi
penuh dari layanan IIIF), ekstraksi membaca berkas itu dan menskalakan titik kontrolnya. Padang 1915 dan Makassar 1916
punya zona simbol. Di Makassar, sawah dan rawa dicetak sebagai arsir halus, sehingga dibaca dari rona kertas dan arah
teksturnya (arsir sawah dua arah, garis rawa satu arah); cakupan sawahnya masih berlubang di tempat arsirnya pucat.
Medan 1913 tidak punya sumber IIIF yang lebih tajam. Rumbia, bambu, dan kuburan belum dibaca.

## Lisensi

Kode di repo ini memakai lisensi MIT (lihat `LICENSE`). Data buatan GEOAI, yaitu titik kontrol (`data/iiif/*.gcp.json`),
tutupan lahan hasil ekstraksi (`data/extract/`, `public/data/extract/`), katalog, dan garis pantai 1866, dilepas dengan
CC0 1.0, sedangkan teks cerita kota memakai CC BY 4.0 (lihat `LICENSE-DATA`). Peta lama berstatus domain publik dan tetap
dikreditkan ke lembaga pemiliknya, kecuali peta Medan 1945 (CC BY 4.0, KITLV Leiden). Citra Sentinel-2 mengikuti ketentuan data terbuka Copernicus, dan Landsat berstatus domain publik
(USGS). MapLibre GL JS (`public/vendor`) memakai BSD-3-Clause dan font EB Garamond (`public/fonts`) memakai SIL Open Font
License, masing-masing dengan file lisensinya sendiri.

Peta Lama dimiliki dan dikelola PT GEOAI Indonesia. Data pribadi yang dicatat situs dan masa simpannya dijelaskan di
[oldmap.geoai.id/privasi](https://oldmap.geoai.id/privasi/). English documentation: `README.en.md`.
