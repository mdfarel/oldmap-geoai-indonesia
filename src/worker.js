// Static assets serve everything that exists; this Worker only runs on misses.
// - /tiles/...webp outside a map's footprint were never written: answer with a transparent tile.
// - /api/*: sign-in by email code (visitors are recorded in D1) and the "kirim peta lama" contribution form.
// - /api/hub/*: geoai.id's back-office reads visitors and offers and can block or erase an address (hub.js).
import { coversHub, handleHub } from "./hub.js";

const EMPTY = Uint8Array.from(atob("UklGRiIAAABXRUJQVlA4TBUAAAAv/8A/EAcQEREAUKT//ymi/6n//QcA"), (c) => c.charCodeAt(0));
const CODE_TTL = 10 * 60 * 1000;          // a code is valid for 10 minutes
const RESEND_AFTER = 60 * 1000;           // one new code per email per minute
const MAX_TRIES = 5;                      // wrong guesses before the code is burned
const SENDS_PER_IP_HOUR = 8;
const VISITOR_TTL = 730 * 24 * 3600 * 1000; // visitor rows unused for 24 months are deleted (see /privasi/)
const PASS_TTL = 365 * 24 * 3600 * 1000;  // a signed-in browser stays signed in for a year

const enc = new TextEncoder();
const b64u = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const b64uText = (s) => b64u(enc.encode(s));
const fromB64uText = (s) => new TextDecoder().decode(Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0)));

async function hmac(secret, msg) {
  const key = await crypto.subtle.importKey("raw", enc.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return b64u(await crypto.subtle.sign("HMAC", key, enc.encode(msg)));
}
function same(a, b) {
  if (a.length !== b.length) return false;
  let d = 0; for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return d === 0;
}
const json = (body, status = 200) => new Response(JSON.stringify(body), {
  status, headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" } });
const fail = (msg, status = 400) => json({ ok: false, error: msg }, status);
const cleanEmail = (e) => String(e || "").trim().toLowerCase();
const validEmail = (e) => e.length <= 200 && /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(e);
const clip = (s, n) => String(s == null ? "" : s).trim().slice(0, n);
const BLOCKED = "Alamat email ini tidak dapat digunakan untuk Peta Lama. Hubungi email@geoai.id apabila menurut Anda hal ini keliru.";
const isBlocked = async (env, email) =>
  (await env.DB.prepare("SELECT 1 AS hit FROM visitors WHERE email = ? AND blocked_at IS NOT NULL").bind(email).first()) !== null;
const escHtml = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

async function makePass(env, email) {
  const exp = Date.now() + PASS_TTL, body = b64uText(email) + "." + exp;
  return body + "." + (await hmac(env.SECRET, "pass|" + body));
}
async function readPass(env, pass) {
  const p = String(pass || "").split(".");
  if (p.length !== 3 || !/^\d+$/.test(p[1]) || +p[1] < Date.now()) return null;
  if (!same(p[2], await hmac(env.SECRET, "pass|" + p[0] + "." + p[1]))) return null;
  try { return fromB64uText(p[0]); } catch (e) { return null; }
}

async function sendMail(env, to, subject, text, html, replyTo) {
  await env.EMAIL.send({
    to, from: { email: env.MAIL_FROM, name: "Peta Lama GEOAI" }, replyTo: replyTo || env.MAIL_REPLY_TO, subject, text, html });
}

async function requestCode(req, env) {
  const { email: raw } = await req.json().catch(() => ({}));
  const email = cleanEmail(raw);
  if (!validEmail(email)) return fail("Alamat email tidak valid.");
  const now = Date.now(), ip = req.headers.get("cf-connecting-ip") || "";
  const prev = await env.DB.prepare("SELECT sent_at FROM codes WHERE email = ?").bind(email).first();
  if (prev && now - prev.sent_at < RESEND_AFTER) return json({ ok: false, wait: true, error: "Kode sebelumnya baru saja dikirim dan masih berlaku." }, 429);
  const sent = await env.DB.prepare("SELECT COUNT(*) AS n FROM sends WHERE ip = ? AND at > ?").bind(ip, now - 3600e3).first();
  if (sent && sent.n >= SENDS_PER_IP_HOUR) return fail("Terlalu banyak permintaan kode. Coba lagi dalam satu jam.", 429);
  if (await isBlocked(env, email)) return fail(BLOCKED, 403);
  const code = String(crypto.getRandomValues(new Uint32Array(1))[0] % 1e6).padStart(6, "0");
  await env.DB.batch([
    env.DB.prepare("INSERT INTO codes (email, hash, expires, tries, sent_at) VALUES (?, ?, ?, 0, ?) " +
      "ON CONFLICT(email) DO UPDATE SET hash = excluded.hash, expires = excluded.expires, tries = 0, sent_at = excluded.sent_at")
      .bind(email, await hmac(env.SECRET, "code|" + email + "|" + code), now + CODE_TTL, now),
    env.DB.prepare("INSERT INTO sends (ip, at) VALUES (?, ?)").bind(ip, now),
    env.DB.prepare("DELETE FROM sends WHERE at < ?").bind(now - 86400e3),
  ]);
  try {
    await sendMail(env, email, "Kode masuk Peta Lama: " + code,
      "Kode masuk Peta Lama Anda: " + code + "\n\nKode berlaku 10 menit. Jika Anda tidak meminta kode ini, abaikan email ini.\n\nPeta Lama, GEOAI\nhttps://oldmap.geoai.id",
      '<div style="font-family:Georgia,serif;color:#2b2218;max-width:420px">' +
      '<p style="font-size:16px">Kode masuk Peta Lama Anda:</p>' +
      '<p style="font-size:32px;letter-spacing:.2em;margin:8px 0 16px">' + code + "</p>" +
      '<p style="font-size:14px;color:#6c5d48">Kode berlaku 10 menit. Jika Anda tidak meminta kode ini, abaikan email ini.</p>' +
      '<p style="font-size:14px;color:#6c5d48">Peta Lama, GEOAI<br><a href="https://oldmap.geoai.id" style="color:#9b3824">oldmap.geoai.id</a></p></div>');
  } catch (e) {
    console.error("send code", e && e.message);
    await env.DB.prepare("DELETE FROM codes WHERE email = ?").bind(email).run();
    return fail("Email kode gagal dikirim. Periksa alamatnya atau coba lagi nanti.", 502);
  }
  return json({ ok: true });
}

async function verifyCode(req, env) {
  const body = await req.json().catch(() => ({}));
  const email = cleanEmail(body.email), code = String(body.code || "").replace(/\D/g, "");
  if (!validEmail(email) || code.length !== 6) return fail("Masukkan kode 6 angka dari email.");
  const row = await env.DB.prepare("SELECT hash, expires, tries FROM codes WHERE email = ?").bind(email).first();
  if (!row || row.expires < Date.now() || row.tries >= MAX_TRIES) return fail("Kode sudah tidak berlaku. Minta kode baru.", 410);
  if (await isBlocked(env, email)) return fail(BLOCKED, 403);
  if (!same(row.hash, await hmac(env.SECRET, "code|" + email + "|" + code))) {
    await env.DB.prepare("UPDATE codes SET tries = tries + 1 WHERE email = ?").bind(email).run();
    return fail("Kode salah. Periksa lagi email Anda.", 401);
  }
  const now = Date.now(), country = (req.cf && req.cf.country) || "", ua = clip(req.headers.get("user-agent"), 300);
  await env.DB.batch([
    env.DB.prepare("DELETE FROM codes WHERE email = ?").bind(email),
    env.DB.prepare("INSERT INTO visitors (email, first_seen, last_seen, visits, country, user_agent) VALUES (?, ?, ?, 1, ?, ?) " +
      "ON CONFLICT(email) DO UPDATE SET last_seen = excluded.last_seen, visits = visits + 1, country = excluded.country, user_agent = excluded.user_agent")
      .bind(email, now, now, country, ua),
  ]);
  return json({ ok: true, email, pass: await makePass(env, email) });
}

async function ping(req, env) {
  const { pass } = await req.json().catch(() => ({}));
  const email = await readPass(env, pass);
  if (!email) return fail("Sesi tidak berlaku.", 401);
  // A pass whose address geoai.id blocked or erased reads as signed out, and the browser goes back to the gate.
  const r = await env.DB.prepare("UPDATE visitors SET last_seen = ?, visits = visits + 1 WHERE email = ? AND blocked_at IS NULL")
    .bind(Date.now(), email).run();
  if (!r.meta.changes) return fail("Sesi tidak berlaku.", 401);
  return json({ ok: true, email });
}

async function contribute(req, env) {
  const b = await req.json().catch(() => ({}));
  const f = { name: clip(b.name, 120), email: cleanEmail(b.email), org: clip(b.org, 160), city: clip(b.city, 120),
    year: clip(b.year, 40), source: clip(b.source, 1000), message: clip(b.message, 3000) };
  if (!f.name) return fail("Nama perlu diisi.");
  if (!validEmail(f.email)) return fail("Alamat email tidak valid.");
  if (!f.city && !f.message) return fail("Ceritakan sedikit tentang peta yang Anda punya.");
  const visitor = await readPass(env, b.pass);
  if (await isBlocked(env, f.email) || (visitor && visitor !== f.email && await isBlocked(env, visitor))) return fail(BLOCKED, 403);
  const r = await env.DB.prepare("INSERT INTO contributions (created, name, email, org, city, year, source, message, visitor) " +
    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id")
    .bind(Date.now(), f.name, f.email, f.org, f.city, f.year, f.source, f.message, visitor || "").first();
  // With the hub connected, geoai.id collects the offer within minutes and emails the team itself.
  if (String(env.HUB_TOKEN || "").trim()) return json({ ok: true });
  const rows = [["Nama", f.name], ["Email", f.email], ["Instansi", f.org], ["Kota", f.city], ["Tahun", f.year],
    ["Sumber atau tautan", f.source], ["Pesan", f.message]].filter((x) => x[1]);
  try {
    await sendMail(env, env.NOTIFY_TO, "Peta Lama: tawaran peta dari " + f.name + (f.city ? " (" + f.city + ")" : ""),
      "Tawaran peta lama #" + r.id + " lewat oldmap.geoai.id\n\n" + rows.map((x) => x[0] + ": " + x[1]).join("\n"),
      '<div style="font-family:Georgia,serif;color:#2b2218"><p>Tawaran peta lama #' + r.id + " lewat oldmap.geoai.id</p><table>" +
      rows.map((x) => '<tr><td style="padding:2px 12px 2px 0;color:#6c5d48;vertical-align:top">' + x[0] + "</td><td>" +
        escHtml(x[1]).replace(/\n/g, "<br>") + "</td></tr>").join("") + "</table></div>", f.email);
  } catch (e) { console.error("notify", e && e.message); }  // the row is saved either way
  return json({ ok: true });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url), { pathname } = url;
    if (pathname.startsWith("/tiles/") && pathname.endsWith(".webp")) {
      return new Response(EMPTY, { headers: { "content-type": "image/webp", "cache-control": "public, max-age=604800" } });
    }
    if (coversHub(pathname) && String(env.HUB_TOKEN || "").trim()) {
      return handleHub(request, env, () => fail("Tidak ditemukan.", 404));
    }
    if (pathname.startsWith("/api/")) {
      if (request.method !== "POST") return fail("Metode tidak didukung.", 405);
      const origin = request.headers.get("origin");
      if (origin && origin !== url.origin) return fail("Asal permintaan tidak dikenal.", 403);
      try {
        if (pathname === "/api/code") return await requestCode(request, env);
        if (pathname === "/api/verify") return await verifyCode(request, env);
        if (pathname === "/api/ping") return await ping(request, env);
        if (pathname === "/api/contribute") return await contribute(request, env);
      } catch (e) {
        console.error(pathname, e && e.stack);
        return fail("Terjadi kesalahan di server. Coba lagi nanti.", 500);
      }
      return fail("Tidak ditemukan.", 404);
    }
    return new Response("Halaman tidak ditemukan.", { status: 404, headers: { "content-type": "text/plain; charset=utf-8" } });
  },
  // daily: drop visitors with no visit for 24 months, as promised on /privasi/, plus stale codes and rate-limit rows
  async scheduled(event, env) {
    const now = Date.now(), cutoff = now - VISITOR_TTL;
    try {
      const r = await env.DB.batch([
        env.DB.prepare("DELETE FROM visitors WHERE last_seen < ? AND blocked_at IS NULL").bind(cutoff),
        env.DB.prepare("DELETE FROM codes WHERE expires < ?").bind(now - 86400e3),
        env.DB.prepare("DELETE FROM sends WHERE at < ?").bind(now - 86400e3),
      ]);
      console.log("cleanup", r.map((x) => x.meta.changes).join(" "));
    } catch (e) { console.error("cleanup", e && e.message); throw e; }
  },
};
