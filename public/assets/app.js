/* Peta Lama (oldmap.geoai.id): swipe-compare old maps and satellite images, with a scroll story per city. */
(function () {
  "use strict";
  var STYLES = { light: "https://tiles.openfreemap.org/styles/positron", dark: "https://tiles.openfreemap.org/styles/dark" };
  var $ = function (s) { return document.querySelector(s); };
  var store = {
    get: function (k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set: function (k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  };
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); };

  var S = { cat: null, byId: {}, city: null, a: null, b: null, mode: "swipe", split: 0.5, fade: 0.65, labels: false, landuse: false,
            overlay: null, chapter: -1, theme: store.get("oldmap-theme") || "auto", styleKey: null };
  var stage = $("#stage"), panel = $("#panel"), mapA, mapB, observer, chapterLock = 0;

  /* ---------- theme ---------- */
  var mq = window.matchMedia("(prefers-color-scheme: dark)");
  function resolved() { return S.theme === "auto" ? (mq.matches ? "dark" : "light") : S.theme; }
  /* paper grain and linen weave, drawn once per theme on a canvas and handed to the CSS (--paper, --linen) */
  var TEX = {};
  function grain(ctx, n, rgb, amax) {
    var img = ctx.createImageData(n, n), d = img.data;
    for (var i = 0; i < d.length; i += 4) { d[i] = rgb[0]; d[i + 1] = rgb[1]; d[i + 2] = rgb[2]; d[i + 3] = Math.random() * amax; }
    ctx.putImageData(img, 0, 0);
  }
  function makeTextures(t) {
    if (TEX[t]) return TEX[t];
    var dark = t === "dark", ink = dark ? [235, 223, 198] : [60, 44, 26], c, x, i, n;
    try {
      c = document.createElement("canvas"); c.width = c.height = n = 180; x = c.getContext("2d");
      grain(x, n, ink, dark ? 9 : 14);
      x.lineCap = "round";
      for (i = 0; i < 26; i++) {           // stray fibres in the sheet
        var px = Math.random() * n, py = Math.random() * n, a = Math.random() * Math.PI, l = 4 + Math.random() * 12;
        x.strokeStyle = "rgba(" + ink.join(",") + "," + (dark ? .05 : .07) * (0.4 + Math.random()) + ")"; x.lineWidth = .6;
        x.beginPath(); x.moveTo(px, py);
        x.quadraticCurveTo(px + Math.cos(a) * l / 2 + Math.random() * 3, py + Math.sin(a) * l / 2, px + Math.cos(a) * l, py + Math.sin(a) * l);
        x.stroke();
      }
      var paper = c.toDataURL("image/png");
      c = document.createElement("canvas"); c.width = c.height = n = 120; x = c.getContext("2d");
      grain(x, n, ink, dark ? 10 : 16);
      for (i = 0; i < n; i += 3) {         // warp and weft, each thread a little thicker or thinner than the next
        x.fillStyle = "rgba(" + ink.join(",") + "," + (dark ? .05 : .07) * (0.5 + Math.random()) + ")"; x.fillRect(0, i, n, 1);
        x.fillStyle = "rgba(" + ink.join(",") + "," + (dark ? .04 : .06) * (0.5 + Math.random()) + ")"; x.fillRect(i, 0, 1, n);
      }
      TEX[t] = { paper: paper, linen: c.toDataURL("image/png") };
    } catch (e) { TEX[t] = null; }
    return TEX[t];
  }
  function paintTextures(t) {
    var T = makeTextures(t), r = document.documentElement.style;
    r.setProperty("--paper", T ? "url(" + T.paper + ")" : "none");
    r.setProperty("--linen", T ? "url(" + T.linen + ")" : "none");
  }
  function applyTheme() {
    var t = resolved(); document.documentElement.dataset.theme = t; paintTextures(t);
    if (mapA && S.styleKey !== t) { S.styleKey = t; [mapA, mapB].forEach(function (m) { m.__ready = false; m.setStyle(STYLES[t], { diff: false }); }); }
  }
  mq.addEventListener("change", function () { if (S.theme === "auto") applyTheme(); });
  var THEME_ICON = { auto: "otomatis", light: "terang", dark: "gelap" };
  function markTheme() {
    document.querySelectorAll("#theme button").forEach(function (b) { b.setAttribute("aria-checked", b.dataset.theme === S.theme); });
  }
  document.querySelectorAll("#theme button").forEach(function (b) {
    b.setAttribute("role", "radio"); b.innerHTML = (window.OLDMAP_ICONS || {})[THEME_ICON[b.dataset.theme]] || b.title;
    b.addEventListener("click", function () { S.theme = b.dataset.theme; store.set("oldmap-theme", S.theme); markTheme(); applyTheme(); });
  });
  markTheme(); paintTextures(resolved());
  $("#mark").innerHTML = (window.OLDMAP_ICONS || {}).peta || "";

  /* ---------- labels for layers ---------- */
  function yearLabel(L) { return (L.circa ? "sekitar " : "") + L.year; }
  var BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"];
  function monthYear(d) { var p = d.split("-"); return BULAN[+p[1] - 1] + " " + p[0]; }
  function accuracy(L) {
    if (L.kind === "s2" || L.kind === "landsat") return "";
    var who = L.kind === "local" || L.own_gcp ? "Diikat GEOAI" : "Titik kontrol dari Allmaps";
    return who + ", " + L.gcp + " titik, selisih rata-rata " + Math.round(L.rmse_m) + " m (terbesar " + Math.round(L.max_m) + " m).";
  }

  /* ---------- maps ---------- */
  // rasters go above every fill and line of the basemap (buildings, roads) and below its top block of labels
  function firstSymbol(m) {
    var ls = m.getStyle().layers.filter(function (l) { return l.id !== "old" && l.id.indexOf("coast") !== 0 && l.id.indexOf("lu-") !== 0; }), last = -1;
    ls.forEach(function (l, i) { if (l.type !== "symbol") last = i; });
    return ls[last + 1] && ls[last + 1].id;
  }
  function setLabels(m) {
    m.getStyle().layers.forEach(function (l) {
      if (l.type !== "symbol" || l.id.indexOf("coast") === 0) return;
      m.setLayoutProperty(l.id, "visibility", S.labels ? "visible" : "none");
      if (S.labels && l.layout && l.layout["text-field"]) {   // labels sit on old maps and imagery: ink lettering on a paper halo
        m.setPaintProperty(l.id, "text-color", "#2b2218"); m.setPaintProperty(l.id, "text-halo-color", "rgba(242,234,216,.92)");
        m.setPaintProperty(l.id, "text-halo-width", 1.6);
      }
    });
  }
  function setRaster(m, lid) {
    if (!m.__ready) return;
    if (m.getLayer("old")) m.removeLayer("old");
    if (m.getSource("old")) m.removeSource("old");
    var L = S.byId[lid]; if (!L) return;
    m.addSource("old", { type: "raster", tileSize: 256, bounds: L.bounds, minzoom: L.minzoom, maxzoom: L.maxzoom,
      tiles: [location.origin + "/tiles/" + L.id + "/{z}/{x}/{y}.webp?v=" + S.cat.version] });
    m.addLayer({ id: "old", type: "raster", source: "old", paint: { "raster-fade-duration": 150 } }, firstSymbol(m));
  }
  /* land use read off the old sheet itself (scripts/extract_landuse.py), drawn on both maps so it can be held against today */
  var LU = { bangunan_batu: "#b3261e", bangunan_kayu: "#d99a1c", blok_pertokoan: "#cf6f8c", kampung: "#5f8f3e", perairan: "#3f7fb5", kebun_kelapa: "#2f8f7a", lahan_basah: "#7fb2d9", rawa: "#7fb2d9", sawah: "#c9b23a" };
  var LU_ZONE = ["kebun_kelapa", "lahan_basah", "rawa", "sawah"];   // read from scattered symbols: a soft zone, not a traced outline
  function luLayer() { var a = S.byId[S.a], b = S.byId[S.b]; return a && a.landuse ? a : b && b.landuse ? b : null; }
  function setLanduse(m) {
    if (!m.__ready) return;
    ["lu-line", "lu-fill"].forEach(function (id) { if (m.getLayer(id)) m.removeLayer(id); });
    if (m.getSource("lu")) m.removeSource("lu");
    var L = luLayer(); if (!S.landuse || !L) return;
    var col = ["match", ["get", "kelas"]]; Object.keys(LU).forEach(function (k) { col.push(k, LU[k]); }); col.push("#888888");
    m.addSource("lu", { type: "geojson", data: "/data/extract/" + L.id + ".geojson?v=" + S.cat.version });
    m.addLayer({ id: "lu-fill", type: "fill", source: "lu", paint: { "fill-color": col, "fill-opacity": ["case", ["in", ["get", "kelas"], ["literal", LU_ZONE]], 0.4, 0.72] } }, firstSymbol(m));
    m.addLayer({ id: "lu-line", type: "line", source: "lu", paint: { "line-color": col, "line-width": 1 }, filter: ["!", ["in", ["get", "kelas"], ["literal", LU_ZONE]]] }, firstSymbol(m));
  }
  function refreshLanduse() {
    var L = luLayer(), btn = $("#landuse"), box = $("#luLegend"), nf = function (v, d) { return v.toLocaleString("id-ID", { maximumFractionDigits: d }); };
    btn.hidden = !L; btn.setAttribute("aria-pressed", !!(S.landuse && L));
    box.hidden = !(S.landuse && L);
    if (!box.hidden) box.innerHTML = "<h4>Tutupan lahan " + esc(yearLabel(L)) + "</h4><ul>" + L.landuse.map(function (c) {
      return '<li><i style="background:' + LU[c.id] + '"></i>' + esc(c.label) + "<span>" + (c.zona ? "sekitar " + nf(c.ha, 0) : nf(c.n, 0) + " poligon, " + nf(c.ha, 1)) + " ha</span></li>"; }).join("") +
      "</ul><p>Dibaca otomatis dari warna cetak" + (L.landuse.some(function (c) { return c.zona; }) ? " dan simbol" : "") + " peta " + esc(L.short) + " " + L.year + " dan belum diperiksa satu per satu." +
      (L.landuse.some(function (c) { return c.zona; }) ? " Zona simbol adalah perkiraan sebaran, dengan tepi yang bisa meleset sekitar 40 m." : "") + "</p>";
    [mapA, mapB].forEach(function (m) { if (m) setLanduse(m); });
  }
  function setOverlay(m) {
    ["coast-label", "coast", "coast-casing"].forEach(function (id) { if (m.getLayer(id)) m.removeLayer(id); });
    if (m.getSource("coast")) m.removeSource("coast");
    if (S.overlay !== "coast1866") return;
    m.addSource("coast", { type: "geojson", data: "/data/coast1866.geojson" });
    m.addLayer({ id: "coast-casing", type: "line", source: "coast", paint: { "line-color": "#1d2327", "line-width": 5, "line-opacity": 0.45 } });
    m.addLayer({ id: "coast", type: "line", source: "coast", paint: { "line-color": "#ffffff", "line-width": 2.5, "line-dasharray": [2, 1.4] } });
    m.addLayer({ id: "coast-label", type: "symbol", source: "coast", layout: { "symbol-placement": "line", "text-field": "Garis pantai 1866",
      "text-font": ["Noto Sans Regular"], "text-size": 13, "text-offset": [0, -1] },
      paint: { "text-color": "#ffffff", "text-halo-color": "#1d2327", "text-halo-width": 1.4 } });
  }
  // the basemap shows only where an old sheet does not reach: tint it as blank paper and a pale sea, not a modern street map
  var TINT = {
    light: { bg: "#e9dfc8", water: "#c6d1c8", green: "#e1d7bd", built: "#ddd0b5", road: "#f4ecda", line: "#cdbf9f" },
    dark: { bg: "#1a1611", water: "#121b1c", green: "#1e1a14", built: "#241e17", road: "#2e271e", line: "#3a3126" }
  };
  function tint(m) {
    var T = TINT[resolved()];
    m.getStyle().layers.forEach(function (l) {
      var id = l.id, set = function (k, v) { try { m.setPaintProperty(id, k, v); } catch (e) {} };
      if (id === "old" || id.indexOf("coast") === 0) return;
      if (l.type === "background") set("background-color", T.bg);
      else if (l.type === "fill") {
        if (/water|ocean|lake|river/.test(id)) set("fill-color", T.water);
        else if (/park|wood|grass|landcover|landuse|forest/.test(id)) set("fill-color", T.green);
        else if (/building|aeroway|pier/.test(id)) set("fill-color", T.built);
        else set("fill-color", T.green);
        set("fill-outline-color", T.line);
      } else if (l.type === "line") {
        if (/water|river|waterway/.test(id)) set("line-color", T.water);
        else if (/boundary|admin/.test(id)) set("line-color", T.line);
        else if (/casing/.test(id)) set("line-color", T.line);
        else set("line-color", T.road);
      }
    });
  }
  function decorate(m, side) {
    tint(m); setRaster(m, side === "a" ? S.a : S.b); setLanduse(m); setOverlay(m); setLabels(m);
  }
  function makeMap(el, side) {
    var m = new maplibregl.Map({ container: el, style: STYLES[resolved()], center: [106.826, -6.152], zoom: 12, minZoom: 8, maxZoom: 18,
      attributionControl: false, dragRotate: false, pitchWithRotate: false, fadeDuration: 0 });
    m.touchZoomRotate.disableRotation();
    m.on("style.load", function () { m.__ready = true; decorate(m, side); });
    m.on("error", function (e) { if (!(e && e.error && /404|Failed to fetch/.test(String(e.error.message || e.error.status)))) console.warn(e && e.error); });
    return m;
  }
  function syncMaps(a, b) {
    var busy = false;
    function link(from, to) {
      from.on("move", function () {
        if (busy) return; busy = true;
        to.jumpTo({ center: from.getCenter(), zoom: from.getZoom(), bearing: from.getBearing(), pitch: from.getPitch() });
        busy = false;
      });
    }
    link(a, b); link(b, a);
  }

  /* ---------- swipe / fade ---------- */
  function layout() {
    var w = stage.clientWidth, x = Math.round(S.split * w);
    $("#divider").style.left = x + "px";
    var el = $("#mapA");
    if (S.mode === "swipe") { el.style.clipPath = "inset(0 " + (w - x) + "px 0 0)"; el.style.opacity = 1; }
    else { el.style.clipPath = "none"; el.style.opacity = S.fade; }
    stage.classList.toggle("fade", S.mode === "fade");
  }
  function setMode(mode) {
    S.mode = mode;
    document.querySelectorAll("#mode button").forEach(function (b) { b.setAttribute("aria-pressed", b.dataset.mode === mode); });
    $("#fadeWrap").hidden = mode !== "fade"; layout();
  }
  document.querySelectorAll("#mode button").forEach(function (b) { b.addEventListener("click", function () { setMode(b.dataset.mode); }); });
  $("#fade").addEventListener("input", function (e) { S.fade = e.target.value / 100; layout(); });
  $("#landuse").addEventListener("click", function () { S.landuse = !S.landuse; refreshLanduse(); });
  $("#labels").addEventListener("click", function () {
    S.labels = !S.labels; this.setAttribute("aria-pressed", S.labels); [mapA, mapB].forEach(function (m) { if (m.__ready) setLabels(m); });
  });
  (function drag() {
    var h = $("#handle"), on = false;
    function at(ev) { var r = stage.getBoundingClientRect(); S.split = Math.min(1, Math.max(0, (ev.clientX - r.left) / r.width)); layout(); }
    h.addEventListener("pointerdown", function (ev) { on = true; h.setPointerCapture(ev.pointerId); stage.classList.add("dragging"); ev.preventDefault(); });
    h.addEventListener("pointermove", function (ev) { if (on) at(ev); });
    function end() { on = false; stage.classList.remove("dragging"); }
    h.addEventListener("pointerup", end); h.addEventListener("pointercancel", end);
    h.addEventListener("keydown", function (ev) {
      var d = ev.key === "ArrowLeft" ? -0.04 : ev.key === "ArrowRight" ? 0.04 : 0;
      if (d) { S.split = Math.min(1, Math.max(0, S.split + d)); layout(); ev.preventDefault(); }
    });
  })();
  new ResizeObserver(function () { layout(); if (mapA) { mapA.resize(); mapB.resize(); } }).observe(stage);

  /* ---------- pickers ---------- */
  function cityLayers() { return S.cat.layers.filter(function (L) { return L.city === S.city.id; }).sort(function (x, y) { return x.year - y.year; }); }
  function fillPickers() {
    ["A", "B"].forEach(function (k) {
      var sel = $("#pick" + k);
      sel.innerHTML = cityLayers().map(function (L) { return '<option value="' + L.id + '">' + esc(yearLabel(L) + ", " + L.short) + "</option>"; }).join("");
    });
  }
  function showPick(k, lid) {
    var L = S.byId[lid]; $("#pick" + k).value = lid;
    $("#pick" + k + "Year").textContent = L.year; $("#pick" + k + "Name").textContent = L.short;
  }
  function setSide(side, lid, keepHash) {
    if (!S.byId[lid]) return;
    S[side] = lid; showPick(side.toUpperCase(), lid);
    var m = side === "a" ? mapA : mapB; if (m && m.__ready) setRaster(m, lid);
    refreshLanduse();
    markTimeline();
    if (!keepHash) writeHash();
  }
  $("#pickA").addEventListener("change", function (e) { setSide("a", e.target.value); });
  $("#pickB").addEventListener("change", function (e) { setSide("b", e.target.value); });

  /* ---------- story ---------- */
  function setOverlayAll(o) { S.overlay = o || null; [mapA, mapB].forEach(function (m) { if (m.__ready) setOverlay(m); }); }
  function activate(i, instant) {
    var ch = S.city.story[i]; if (!ch) return;
    S.chapter = i;
    document.querySelectorAll(".ch").forEach(function (el) { el.classList.toggle("on", +el.dataset.i === i); });
    setSide("a", ch.a, true); setSide("b", ch.b, true); setOverlayAll(ch.overlay);
    if (S.mode !== "swipe") setMode("swipe");
    S.split = 0.5; layout();
    var cam = { center: ch.center, zoom: ch.zoom, bearing: 0, pitch: 0 };
    if (instant) mapB.jumpTo(cam); else mapB.flyTo(Object.assign(cam, { duration: 1800, essential: true }));
    writeHash();
  }
  function sourcesHTML() {
    return '<section class="block"><h3>Sumber peta dan citra</h3><ul class="src">' + cityLayers().map(function (L) {
      var sat = L.kind === "s2" || L.kind === "landsat";
      var when = sat ? monthYear(L.dates[0]) + " sampai " + monthYear(L.dates[L.dates.length - 1]) + ", " + L.dates.length + " tanggal perekaman." : "";
      var acc = accuracy(L);
      return '<li><div class="y">' + L.year + '</div><div><p class="t"><a href="' + esc(L.link) + '" target="_blank" rel="noopener">' + esc(L.title) + "</a></p>" +
        "<p>" + esc(L.creator) + ". " + esc(L.holder) + ". " + esc(L.rights) + ".</p>" +
        "<p>" + esc(L.note) + (when ? " " + esc(when) : "") + "</p>" +
        (acc ? "<p>" + esc(acc) + (L.georef ? ' <a href="' + esc(L.georef) + '" target="_blank" rel="noopener">Lihat titik kontrol</a>' : "") + "</p>" : "") +
        "</div></li>";
    }).join("") + "</ul></section>";
  }
  var METHOD = '<section class="block"><h3>Cara peta ini disusun</h3>' +
    "<p>Peta lama diambil dari koleksi digital perpustakaan dan arsip melalui IIIF, dan kami hanya memakai yang berstatus domain publik. " +
    "Titik kontrolnya berasal dari anotasi georeferensi di Allmaps. Peta yang belum dianotasi di sana, seperti Cronenberg 1866 dan peta laut Admiralty, kami ikat sendiri. " +
    "Setiap peta ditempatkan dengan transformasi Helmert: digeser, diputar, dan diskalakan seragam, sehingga bentuk lembar aslinya tidak ikut tertarik. Transformasi afin hanya kami pakai bila titik kontrolnya cukup banyak dan uji silang menunjukkan kertasnya memang menyusut tidak merata. Bagian yang jauh dari titik kontrol tetap bisa sedikit bergeser.</p>" +
    "<p>Citra sekitar 1990 (untuk Denpasar sekitar 1995) adalah median piksel bebas awan Landsat 5 TM, citra sekitar 2001 dari Landsat 7 ETM+ sebelum Mei 2003 (keduanya USGS Collection 2), dan citra terbaru adalah median piksel bebas awan " +
    "Sentinel-2 L2A, keduanya diambil dari Microsoft Planetary Computer. Peta dasar dan nama jalan dari OpenFreeMap, berbasis data © kontributor OpenStreetMap dan OpenMapTiles.</p></section>";
  // same markup as scripts/build_pages.py, which pre-renders it into /kota/<id>/ for crawlers
  function faqHTML() {
    var f = S.cat.faq || []; if (!f.length) return "";
    return '<section class="block faq"><h3>Tanya jawab</h3>' + f.map(function (x) { return "<h4>" + esc(x[0]) + "</h4><p>" + esc(x[1]) + "</p>"; }).join("") + "</section>";
  }
  function townsHTML(cur) {
    return '<section class="block"><h3>Kota lain di Peta Lama</h3><ul class="towns">' + S.cat.cities.map(function (c) {
      var ys = S.cat.layers.filter(function (L) { return L.city === c.id; }).map(function (L) { return L.year; });
      return '<li><a href="/kota/' + c.id + '/" data-city="' + c.id + '"' + (c.id === cur ? ' aria-current="page"' : "") + ">" + esc(c.name) +
        "</a> <span>" + Math.min.apply(null, ys) + "&nbsp;sampai&nbsp;" + Math.max.apply(null, ys) + "</span></li>";
    }).join("") + "</ul></section>";
  }
  function setPageMeta(C) {   // keep the tab title, heading and canonical in step with the city on screen
    if (location.pathname === "/" && C.id === S.cat.cities[0].id) return;   // the home page keeps its own title
    var ys = cityLayers().map(function (L) { return L.year; }), a = Math.min.apply(null, ys), z = Math.max.apply(null, ys);
    var nm = C.name + (C.old && C.old !== C.name ? " (" + C.old + ")" : "");
    document.title = "Peta Lama " + nm + " " + a + " sampai " + z + " | GEOAI";
    var h1 = $("#pageTitle"); if (h1) h1.textContent = "Peta lama " + nm + ", " + a + " sampai " + z;
    var can = document.querySelector('link[rel="canonical"]'); if (can) can.href = "https://oldmap.geoai.id/kota/" + C.id + "/";
  }
  $("#story").addEventListener("click", function (ev) {
    var a = ev.target.closest("a[data-city]"); if (!a || ev.metaKey || ev.ctrlKey || ev.shiftKey) return;
    ev.preventDefault(); if (a.dataset.city !== S.city.id) setCity(a.dataset.city);
  });
  function renderCity() {
    var C = S.city;
    $("#cityName").textContent = C.name; $("#cityOld").textContent = C.old && C.old !== C.name ? C.old : "";
    document.querySelectorAll("#cityList a").forEach(function (b) { b.setAttribute("aria-current", b.dataset.city === C.id); });
    var h = '<p class="lede">' + esc(C.lede) + "</p>" + (C.guide ? '<p class="guide">' + esc(C.guide) + "</p>" : "");
    C.story.forEach(function (ch, i) {
      var A = S.byId[ch.a], B = S.byId[ch.b];
      h += '<section class="ch" data-i="' + i + '" tabindex="0"><p class="eyebrow">' + esc(yearLabel(A)) + " dan " + esc(yearLabel(B)) + "</p>" +
        "<h2>" + esc(ch.title) + "</h2>" + ch.body.map(function (p) { return "<p>" + esc(p) + "</p>"; }).join("") +
        (ch.overlay === "coast1866" ? '<p class="key"><i></i>Garis pantai 1866, digambar ulang GEOAI dari peta Cronenberg</p>' : "") + "</section>";
    });
    h += sourcesHTML() + METHOD + faqHTML() + townsHTML(C.id) + '<p class="foot">Disusun oleh <a href="https://geoai.id" target="_blank" rel="noopener">GEOAI</a>, Desember 2026. <a href="/privasi/">Kebijakan privasi</a>.</p><div class="spacer"></div>';
    $("#story").innerHTML = h;
    fillPickers(); renderTimeline();
    document.querySelectorAll(".ch").forEach(function (el) {
      el.addEventListener("click", function () { lockScroll(); activate(+el.dataset.i); });
      el.addEventListener("keydown", function (ev) { if (ev.key === "Enter") { lockScroll(); activate(+el.dataset.i); } });
    });
    observeChapters(); setPageMeta(C);
  }
  function renderTimeline() {
    var ls = cityLayers();
    $("#timeline").innerHTML = ls.map(function (L) {
      return '<button type="button" class="tl" data-id="' + L.id + '" title="' + esc(yearLabel(L) + ", " + L.short) + '"><i></i>' + L.year + "</button>";
    }).join("");
    document.querySelectorAll(".tl").forEach(function (b) { b.addEventListener("click", function () { pickYear(b.dataset.id); }); });
    markTimeline();
  }
  function markTimeline() {
    document.querySelectorAll(".tl").forEach(function (b) {
      b.classList.toggle("is-a", b.dataset.id === S.a); b.classList.toggle("is-b", b.dataset.id === S.b);
      b.setAttribute("aria-pressed", b.dataset.id === S.a || b.dataset.id === S.b);
    });
  }
  // a year with its own chapter opens that chapter; the latest image goes to the right side; any other year goes left
  function pickYear(lid) {
    var ls = cityLayers(), idx = -1;
    S.city.story.forEach(function (ch, i) { if (idx < 0 && ch.a === lid) idx = i; });
    if (idx >= 0) { chapterLock = Date.now() + 1500; activate(idx); scrollToChapter(idx); return; }
    if (lid === ls[ls.length - 1].id) setSide("b", lid); else setSide("a", lid);
  }
  function scrollToChapter(i) {
    var el = document.querySelector('.ch[data-i="' + i + '"]'); if (!el) return;
    panel.scrollTo({ top: el.offsetTop - $("#head").offsetHeight - 4, behavior: "smooth" });
  }
  function lockScroll() { chapterLock = Date.now() + 900; }
  function observeChapters() {
    if (observer) observer.disconnect();
    observer = new IntersectionObserver(function (entries) {
      if (Date.now() < chapterLock) return;
      entries.forEach(function (en) { if (en.isIntersecting) { var i = +en.target.dataset.i; if (i !== S.chapter) activate(i); } });
    }, { root: panel, rootMargin: "-40% 0px -55% 0px", threshold: 0 });
    document.querySelectorAll(".ch").forEach(function (el) { observer.observe(el); });
  }
  function setCity(id, fromHash) {
    var C = S.cat.cities.filter(function (c) { return c.id === id; })[0] || S.cat.cities[0];
    S.city = C; S.chapter = -1; renderCity(); lockScroll(); panel.scrollTop = 0;
    if (!fromHash) activate(0, false);
  }

  /* ---------- city list: one slip on the map, opening a list grouped by island ---------- */
  var ISLANDS = [["Jawa", ["jakarta", "bandung", "semarang", "yogyakarta", "surakarta", "surabaya"]], ["Sumatra", ["medan", "palembang", "padang"]],
    ["Kalimantan", ["banjarmasin", "pontianak"]], ["Sulawesi", ["makassar", "manado"]], ["Bali dan Nusa Tenggara", ["denpasar", "kupang"]],
    ["Maluku", ["ambon"]]];
  function buildCityList(cities) {
    var byId = {}, seen = {}, groups = ISLANDS.map(function (g) { return [g[0], g[1].slice()]; });
    cities.forEach(function (c) { byId[c.id] = c; });
    groups.forEach(function (g) { g[1] = g[1].filter(function (id) { seen[id] = 1; return byId[id]; }); });
    var rest = cities.filter(function (c) { return !seen[c.id]; }).map(function (c) { return c.id; });
    if (rest.length) groups.push(["Lainnya", rest]);
    var list = $("#cityList"), btn = $("#cityBtn");
    list.innerHTML = groups.filter(function (g) { return g[1].length; }).map(function (g) {
      return '<div class="city-group" role="group" aria-label="' + esc(g[0]) + '"><h4>' + esc(g[0]) + "</h4>" + g[1].map(function (id) {
        var c = byId[id];
        return '<a href="/kota/' + id + '/" data-city="' + id + '">' + esc(c.name) + (c.old && c.old !== c.name ? "<span>" + esc(c.old) + "</span>" : "") + "</a>";
      }).join("") + "</div>";
    }).join("");
    function open(on) {
      list.hidden = !on; btn.setAttribute("aria-expanded", on);
      if (on) { var cur = list.querySelector('[aria-current="true"]') || list.querySelector("a"); if (cur) cur.focus(); }
    }
    btn.addEventListener("click", function () { open(list.hidden); });
    list.addEventListener("click", function (ev) {
      var b = ev.target.closest("a[data-city]"); if (!b || ev.metaKey || ev.ctrlKey || ev.shiftKey) return;
      ev.preventDefault(); open(false); btn.focus(); if (b.dataset.city !== S.city.id) setCity(b.dataset.city);
    });
    document.addEventListener("keydown", function (ev) { if (ev.key === "Escape" && !list.hidden) { open(false); btn.focus(); } });
    document.addEventListener("pointerdown", function (ev) { if (!list.hidden && !$("#city").contains(ev.target)) open(false); });
  }

  /* ---------- hash: #kota/kiri/kanan/zoom/lat/lon ---------- */
  var hashTimer;
  function writeHash() {
    clearTimeout(hashTimer);
    hashTimer = setTimeout(function () {
      if (!mapB || !S.city) return;
      var c = mapB.getCenter();
      // the path names the city (/kota/<id>/, crawlable); the hash keeps the exact view, as before
      var path = location.pathname === "/" && S.city.id === S.cat.cities[0].id ? "/" : "/kota/" + S.city.id + "/";
      history.replaceState(null, "", path + "#" + [S.city.id, S.a, S.b, mapB.getZoom().toFixed(2), c.lat.toFixed(5), c.lng.toFixed(5)].join("/"));
    }, 250);
  }
  function readHash() {
    var p = location.hash.replace(/^#/, "").split("/");
    if (p.length < 3) { var m = location.pathname.match(/^\/kota\/([a-z-]+)\/?$/); return m ? { city: m[1] } : null; }
    return { city: p[0], a: p[1], b: p[2], zoom: +p[3], lat: +p[4], lng: +p[5] };
  }

  /* ---------- sign-in on first visit (email code) and the "kirim peta" form ---------- */
  function api(path, body) {
    return fetch(path, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) })
      .then(function (r) { return r.json().catch(function () { return { ok: false }; }).then(function (j) { j.status = r.status; return j; }); })
      .catch(function () { return { ok: false, error: "Tidak dapat terhubung. Periksa koneksi Anda." }; });
  }
  var appEl = document.querySelector(".app");
  function lockApp(on) { if (on) appEl.setAttribute("inert", ""); else if (!document.querySelector(".modal:not([hidden])[data-open]")) appEl.removeAttribute("inert"); }
  (function gate() {
    var root = document.documentElement, g = $("#gate"), fE = $("#gateEmail"), fC = $("#gateCode"), err = $("#gateErr"), email = "", timer;
    $("#gateMark").innerHTML = (window.OLDMAP_ICONS || {}).peta || "";
    function show(on) {
      /* a first visit gets one sheet: the welcome flow sits above the sign-in form, and goes back to its own sheet ("Tentang") afterwards */
      var core = $("#introCore");
      if (on) {
        root.dataset.gate = "1"; g.setAttribute("data-open", ""); lockApp(true);
        if (!store.get("oldmap-intro")) { $("#gateIntro").appendChild(core); g.classList.add("welcome"); }
        else setTimeout(function () { fE.email.focus(); }, 50);
      } else {
        if (g.classList.contains("welcome")) { var sh = $("#intro .sheet"); sh.insertBefore(core, sh.querySelector(".note")); g.classList.remove("welcome"); store.set("oldmap-intro", "1"); }
        delete root.dataset.gate; g.removeAttribute("data-open"); lockApp(false); showIntro(true);
      }
    }
    function busy(form, on) { form.querySelector("[type=submit]").disabled = on; }
    function cooldown(sec) {
      var b = $("#gateResend"); clearInterval(timer);
      function tick() { b.disabled = sec > 0; b.textContent = sec > 0 ? "Kirim ulang (" + sec + ")" : "Kirim ulang"; if (sec <= 0) clearInterval(timer); sec--; }
      tick(); timer = setInterval(tick, 1000);
    }
    function send(addr) {
      err.textContent = ""; busy(fE, true);
      return api("/api/code", { email: addr }).then(function (r) {
        busy(fE, false);
        if (!r.ok && !r.wait) { err.textContent = r.error || "Kode gagal dikirim."; return false; }
        email = addr; $("#gateTo").textContent = addr; fE.hidden = true; fC.hidden = false; fC.code.value = ""; fC.code.focus(); cooldown(60);
        if (r.wait) err.textContent = r.error;
        return true;
      });
    }
    fE.addEventListener("submit", function (ev) {
      ev.preventDefault(); var a = fE.email.value.trim().toLowerCase();
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(a)) { err.textContent = "Alamat email tidak valid."; return; }
      send(a);
    });
    fC.code.addEventListener("input", function () {
      fC.code.value = fC.code.value.replace(/\D/g, "").slice(0, 6);
      if (fC.code.value.length === 6) fC.requestSubmit ? fC.requestSubmit() : fC.dispatchEvent(new Event("submit"));
    });
    fC.addEventListener("submit", function (ev) {
      ev.preventDefault(); if (fC.code.value.length !== 6) { err.textContent = "Masukkan kode 6 angka dari email."; return; }
      err.textContent = ""; busy(fC, true);
      api("/api/verify", { email: email, code: fC.code.value }).then(function (r) {
        busy(fC, false);
        if (!r.ok) { err.textContent = r.error || "Kode tidak dapat diperiksa."; fC.code.select(); return; }
        store.set("oldmap-pass", r.pass); store.set("oldmap-email", r.email); show(false);
      });
    });
    $("#gateContact").addEventListener("click", function () { openNeed(); });
    $("#gateResend").addEventListener("click", function () { if (email) send(email); });
    $("#gateBack").addEventListener("click", function () { err.textContent = ""; fC.hidden = true; fE.hidden = false; fE.email.value = email; fE.email.focus(); });
    var pass = store.get("oldmap-pass");
    if (!pass) show(true);
    else api("/api/ping", { pass: pass }).then(function (r) {   // a visit by a known reader; a pass the server rejects means sign in again
      if (r.status === 401) { store.set("oldmap-pass", ""); show(true); }
    });
  })();
  var openNeed = function () {}, showIntro = function () {};
  /* the intro sheet: what the site is and how it is made, shown once after sign-in and again from "Tentang" */
  (function intro() {
    var m = $("#intro"), back;
    $("#introMark").innerHTML = (window.OLDMAP_ICONS || {}).peta || "";
    function open(on) {
      if (on) { back = document.activeElement; m.hidden = false; m.setAttribute("data-open", ""); lockApp(true); setTimeout(function () { m.querySelector("[data-close]").focus({ preventScroll: true }); m.querySelector(".sheet").scrollTop = 0; }, 50); }
      else { m.hidden = true; m.removeAttribute("data-open"); lockApp(false); store.set("oldmap-intro", "1"); if (back && back.focus) back.focus(); }
    }
    var tabs = [].slice.call($("#introCore").querySelectorAll("[role=tab]")), at = 0;   // the flow may be sitting in the sign-in sheet at this point
    function step(k, focus) {
      at = Math.max(0, Math.min(tabs.length - 1, k));
      tabs.forEach(function (t, i) {
        t.setAttribute("aria-selected", i === at ? "true" : "false"); t.tabIndex = i === at ? 0 : -1; t.classList.toggle("done", i < at);
        $("#" + t.getAttribute("aria-controls")).hidden = i !== at;
      });
      $("#flow").style.setProperty("--at", at / (tabs.length - 1));
      $("#flowPrev").disabled = at === 0; $("#flowNext").disabled = at === tabs.length - 1;
      if (focus) tabs[at].focus();
    }
    tabs.forEach(function (t, i) { t.addEventListener("click", function () { step(i); }); });
    $("#flow").addEventListener("keydown", function (ev) {
      if (ev.key === "ArrowRight") step(at + 1, true); else if (ev.key === "ArrowLeft") step(at - 1, true);
    });
    $("#flowPrev").addEventListener("click", function () { step(at - 1); });
    $("#flowNext").addEventListener("click", function () { step(at + 1); });
    step(0);
    showIntro = function (first) { if (!first || !store.get("oldmap-intro")) { step(0); open(true); } };
    $("#introOpen").addEventListener("click", function () { step(0); open(true); });
    $("#introContact").addEventListener("click", function () { open(false); openNeed(); });
    m.addEventListener("click", function (ev) { if (ev.target === m || ev.target.closest("[data-close]")) open(false); });
    document.addEventListener("keydown", function (ev) { if (ev.key === "Escape" && !m.hidden) open(false); });
    if (store.get("oldmap-pass")) showIntro(true);   // signed in on an earlier visit, before this sheet existed
  })();
  (function give() {
    var m = $("#give"), f = $("#giveForm"), done = $("#giveDone"), err = $("#giveErr"), back, need = false;
    var T = $("#giveTitle"), P = $("#giveLead"), t0 = T.textContent, p0 = P.textContent;
    function open(on, asNeed) {
      if (on) {
        need = !!asNeed;   // the same form takes a map on offer or, from the intro sheet, a request for work
        T.textContent = need ? "Ceritakan kebutuhan Anda" : t0;
        P.textContent = need ? "Tuliskan peta atau arsip yang Anda punya dan apa yang ingin dicapai, misalnya georeferensi, digitasi tutupan lahan, atau inventarisasi koleksi. Tim GEOAI akan membalas lewat email." : p0;
        back = document.activeElement; m.hidden = false; m.setAttribute("data-open", ""); lockApp(true);
        f.hidden = false; done.hidden = true; err.textContent = "";
        if (!f.email.value) f.email.value = store.get("oldmap-email") || "";
        if (!f.city.value && S.city) f.city.value = S.city.name;
        setTimeout(function () { (f.name.value ? f.message : f.name).focus(); }, 50);
      } else { m.hidden = true; m.removeAttribute("data-open"); lockApp(false); if (back) back.focus(); }
    }
    $("#giveOpen").addEventListener("click", function () { open(true); });
    openNeed = function () { open(true, true); };
    m.addEventListener("click", function (ev) { if (ev.target === m || ev.target.closest("[data-close]")) open(false); });
    document.addEventListener("keydown", function (ev) { if (ev.key === "Escape" && !m.hidden) open(false); });
    f.addEventListener("submit", function (ev) {
      ev.preventDefault(); err.textContent = "";
      var d = {}; ["name", "email", "org", "city", "year", "source", "message"].forEach(function (k) { d[k] = f[k].value.trim(); });
      if (!d.name) { err.textContent = "Nama perlu diisi."; f.name.focus(); return; }
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(d.email)) { err.textContent = "Alamat email tidak valid."; f.email.focus(); return; }
      if (!d.city && !d.message) { err.textContent = "Isi kota atau ceritakan sedikit tentang peta yang Anda punya."; return; }
      if (need) d.message = "[Kebutuhan layanan] " + d.message;
      d.pass = store.get("oldmap-pass") || "";
      var b = f.querySelector("[type=submit]"); b.disabled = true;
      api("/api/contribute", d).then(function (r) {
        b.disabled = false;
        if (!r.ok) { err.textContent = r.error || "Gagal mengirim. Coba lagi nanti."; return; }
        ["org", "year", "source", "message"].forEach(function (k) { f[k].value = ""; });
        f.hidden = true; done.hidden = false; done.querySelector("[data-close]").focus();
      });
    });
  })();

  /* ---------- boot ---------- */
  fetch("/data/catalog.json").then(function (r) { return r.json(); }).then(function (cat) {
    S.cat = cat; cat.layers.forEach(function (L) { S.byId[L.id] = L; });
    buildCityList(cat.cities);
    S.styleKey = resolved();
    mapB = makeMap("mapB", "b"); mapA = makeMap("mapA", "a");
    // bottom corners stack upwards from the last control added, so the scale bar goes in first to sit under the zoom buttons
    mapB.addControl(new maplibregl.ScaleControl({ maxWidth: 100 }), "bottom-right");
    mapB.addControl(new maplibregl.NavigationControl({ showCompass: false }), "bottom-right");
    syncMaps(mapA, mapB);
    window.__oldmap = { mapA: mapA, mapB: mapB, S: S };
    mapB.on("moveend", writeHash);
    var h = readHash(), C = h && cat.cities.filter(function (c) { return c.id === h.city; })[0];
    if (C && S.byId[h.a] && S.byId[h.b]) {
      setCity(C.id, true); setSide("a", h.a, true); setSide("b", h.b, true);
      if (isFinite(h.zoom) && isFinite(h.lat) && isFinite(h.lng)) mapB.jumpTo({ center: [h.lng, h.lat], zoom: h.zoom });
      else mapB.jumpTo({ center: C.center, zoom: C.zoom });
    } else {
      setCity((C || cat.cities[0]).id, true); activate(0, true);
    }
    layout();
  }).catch(function (e) {
    $("#story").innerHTML = '<p class="lede">Katalog peta gagal dimuat. Coba muat ulang halaman.</p>'; console.error(e);
  });
})();
