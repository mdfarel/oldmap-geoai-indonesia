// The hub API: how geoai.id, the back-office for every GEOAI platform, reads who signed in to Peta Lama and
// the old maps people offered through "Kirim peta". The shapes are a contract shared with geoai.id
// (shared/hub.ts in mdfarel/website-geoai-2026), so every key below is public API: rename one here and the
// admin there breaks. Ported from BIRRU Indonesia Timur (birru-bluecarbon/src/hub.js), plus the leads half
// that Enviro offers.
//
//   GET    /api/hub/info                          what this platform offers the hub
//   GET    /api/hub/leads?limit                   map offers not yet collected, oldest first
//   POST   /api/hub/leads/ack {ids}               delete collected ones: contributions is an outbox
//   GET    /api/hub/users?q&status&limit&offset   signed-in addresses, newest first
//   GET    /api/hub/users/{email}                 one of them
//   POST   /api/hub/users/{email}/block {reason}  refuse the address
//   POST   /api/hub/users/{email}/unblock         lift that, no new code needed
//   DELETE /api/hub/users/{email}                 erase the address and its uncollected offers
//
// One shared secret, HUB_TOKEN, and it fails closed: unset or empty, every hub path answers like an unknown
// /api path. Set, a missing or wrong token gets 401. The token travels in X-Hub-Token only. Errors are
// {"detail": ...}, which is what geoai.id reads.
//
// A pass is a signed token kept in the browser, not a row, so there are no sessions to list: browsers is 0
// and sessions is []. A block or an erasure still takes effect on the reader's next visit, because /api/ping
// answers 401 for an address that is blocked or no longer known (worker.js).

const PREFIX = "/api/hub";
const DEFAULT_LIMIT = 100;
const MAX_LIMIT = 500;
const MAX_OFFSET = 1_000_000;
const MAX_Q = 320;
const MAX_REASON = 500;
const MAX_ACK = 500;
const PER_STATEMENT = 90;  // ids per DELETE, below D1's 100 bound parameters
const STATUSES = ["all", "active", "blocked"];
const CONTROL = /\p{Cc}/u;
const KEEP_OUT = { "cache-control": "no-store", "x-robots-tag": "noindex, nofollow, noarchive" };

const INFO = { platform: "oldmap", name: "Peta Lama", version: 1, capabilities: ["leads", "users"] };

const enc = new TextEncoder();
async function sha256(s) {
  return [...new Uint8Array(await crypto.subtle.digest("SHA-256", enc.encode(s)))].map((b) => b.toString(16).padStart(2, "0")).join("");
}
function same(a, b) {
  if (a.length !== b.length) return false;
  let d = 0; for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return d === 0;
}
function reply(data, status = 200, headers = {}) {
  return new Response(JSON.stringify(data), { status, headers: { "content-type": "application/json; charset=utf-8", ...KEEP_OUT, ...headers } });
}

/** A request the hub turns down, answered as {"detail": message}. */
class Refusal extends Error {
  constructor(status, detail, headers = {}) { super(detail); this.status = status; this.headers = headers; }
}

export const coversHub = (path) => path === PREFIX || path.startsWith(PREFIX + "/");

/** `unknown` is what any other unknown /api path answers, so a Worker without HUB_TOKEN does not reveal the hub. */
export async function handleHub(request, env, unknown) {
  try {
    const token = String(env.HUB_TOKEN || "").trim();
    if (!token) return unknown();
    // Both sides hashed first, so the comparison runs over equal lengths and says nothing about the token's.
    if (!same(await sha256(request.headers.get("x-hub-token") || ""), await sha256(token))) return reply({ detail: "unauthorized" }, 401);
    return reply(await route(request, env));
  } catch (e) {
    if (e instanceof Refusal) return reply({ detail: e.message }, e.status, e.headers);
    // The method only, not the path: a hub path holds an email address.
    console.error("hub request failed (" + request.method + ")", String(e && e.message || e).replace(/[^\s@]+@[^\s@]+/g, "[email]"));
    return reply({ detail: "internal error" }, 500);
  }
}

async function route(request, env) {
  const url = new URL(request.url);
  const path = url.pathname.slice(PREFIX.length);  // still percent-encoded, so an address stays one segment
  if (path === "/info") { allow(request, "GET"); return INFO; }
  if (path === "/leads") { allow(request, "GET"); return listLeads(env, url.searchParams); }
  if (path === "/leads/ack") { allow(request, "POST"); return ackLeads(env, await readBody(request)); }
  if (path === "/users") { allow(request, "GET"); return listUsers(env, url.searchParams); }
  const m = /^\/users\/([^/]+)(\/block|\/unblock)?$/.exec(path);
  if (!m) throw new Refusal(404, "Not Found");
  const email = pathEmail(m[1]);
  if (m[2] === "/block") { allow(request, "POST"); return blockUser(env, email, reason(await readBody(request))); }
  if (m[2] === "/unblock") { allow(request, "POST"); return unblockUser(env, email); }
  allow(request, "GET", "DELETE");
  return request.method === "DELETE" ? deleteUser(env, email) : userDetail(env, email);
}

function allow(request, ...methods) {
  if (!methods.includes(request.method)) throw new Refusal(405, "Method Not Allowed", { allow: methods.join(", ") });
}

/** The path's address, normalised the way the gate stored it (trimmed, lower case). */
function pathEmail(segment) {
  let s = "";
  try { s = decodeURIComponent(segment); } catch (e) { /* malformed percent-encoding */ }
  s = s.trim().toLowerCase();
  if (!s || s.length > 254 || CONTROL.test(s)) throw new Refusal(404, "unknown user");
  return s;
}

/** A JSON object body, or {} for an empty one. */
async function readBody(request) {
  const text = await request.text();
  if (!text.trim()) return {};
  let body;
  try { body = JSON.parse(text); } catch (e) { throw new Refusal(400, "body must be a JSON object"); }
  if (typeof body !== "object" || body === null || Array.isArray(body)) throw new Refusal(400, "body must be a JSON object");
  return body;
}

/** An optional integer query parameter; absent or empty means the default. */
function integer(params, name, fallback, min, max) {
  const raw = params.get(name);
  if (raw === null || raw === "") return fallback;
  const n = /^\d{1,7}$/.test(raw) ? Number(raw) : NaN;
  if (!(n >= min && n <= max)) throw new Refusal(400, name + " must be an integer from " + min + " to " + max);
  return n;
}

const iso = (ms) => new Date(ms).toISOString();
const blank = (s) => (s == null || String(s).trim() === "" ? null : String(s).trim());

// ── Leads: the "Kirim peta" offers ───────────────────────────────────────────────────────────────────────────

function hubLead(r) {
  const context = {};
  for (const [k, v] of [["city", r.city], ["year", r.year], ["source", r.source]]) if (blank(v)) context[k] = blank(v);
  // The form's email is the contact; the signed-in address is kept when it differs.
  if (blank(r.visitor) && r.visitor !== r.email) context.signed_in_as = r.visitor;
  return {
    id: String(r.id),
    created_at: iso(r.created),
    type: "map_offer",
    type_label: "Old map offer",
    name: r.name,
    email: r.email,
    phone: null,
    company: blank(r.org),
    message: blank(r.message),
    context,
  };
}

/** The list itself, oldest first: geoai.id acks each page and asks again until one comes back short. */
async function listLeads(env, params) {
  const limit = integer(params, "limit", DEFAULT_LIMIT, 1, MAX_LIMIT);
  const { results } = await env.DB.prepare(
    "SELECT id, created, name, email, org, city, year, source, message, visitor FROM contributions ORDER BY created, id LIMIT ?").bind(limit).all();
  return results.map(hubLead);
}

async function ackLeads(env, body) {
  const ids = body.ids;
  if (!Array.isArray(ids) || !ids.length || ids.length > MAX_ACK) throw new Refusal(400, "ids must be a list of 1 to " + MAX_ACK + " lead ids");
  if (!ids.every((id) => typeof id === "string" && /^\d{1,15}$/.test(id))) throw new Refusal(400, "ids must be Peta Lama lead ids");
  const nums = [...new Set(ids.map(Number))], statements = [];
  for (let i = 0; i < nums.length; i += PER_STATEMENT) {
    const chunk = nums.slice(i, i + PER_STATEMENT);
    statements.push(env.DB.prepare("DELETE FROM contributions WHERE id IN (" + chunk.map(() => "?").join(", ") + ")").bind(...chunk));
  }
  const results = await env.DB.batch(statements);
  return { deleted: results.reduce((n, r) => n + (r.meta.changes || 0), 0) };
}

// ── Users: addresses that signed in with an email code ───────────────────────────────────────────────────────

const USER_SELECT = "SELECT email, first_seen, last_seen, visits, country, blocked_at, blocked_reason FROM visitors";
// ?1 IS NULL and a CASE on ?2 rather than a built WHERE clause; instr() rather than LIKE, so % and _ are plain.
const USER_FILTER = " WHERE (?1 IS NULL OR instr(email, ?1) > 0) AND CASE ?2 WHEN 'active' THEN blocked_at IS NULL " +
  "WHEN 'blocked' THEN blocked_at IS NOT NULL ELSE 1 END";
const USER_ONE = USER_SELECT + " WHERE email = ?1";

function hubUser(r) {
  return {
    email: r.email,
    first_verified_at: iso(r.first_seen),
    last_seen_at: iso(r.last_seen),
    visits: r.visits,
    browsers: 0,
    runs: 0,
    last_run_at: null,
    modules: [],
    country: r.country || null,
    city: null,
    blocked_at: r.blocked_at == null ? null : iso(r.blocked_at),
    blocked_reason: r.blocked_reason || null,
  };
}

async function listUsers(env, params) {
  const q = params.get("q") || "";
  if (q.length > MAX_Q) throw new Refusal(400, "q must be at most " + MAX_Q + " characters");
  if (CONTROL.test(q)) throw new Refusal(400, "q must not contain control characters");
  const needle = q.trim().toLowerCase() || null;
  const status = params.get("status") || "all";
  if (!STATUSES.includes(status)) throw new Refusal(400, "status must be all, active or blocked");
  const limit = integer(params, "limit", DEFAULT_LIMIT, 1, MAX_LIMIT);
  const offset = integer(params, "offset", 0, 0, MAX_OFFSET);
  // One batch, so the total and the page come from the same snapshot.
  const [counted, page] = await env.DB.batch([
    env.DB.prepare("SELECT count(*) AS total FROM visitors" + USER_FILTER).bind(needle, status),
    env.DB.prepare(USER_SELECT + USER_FILTER + " ORDER BY first_seen DESC, email LIMIT ?3 OFFSET ?4").bind(needle, status, limit, offset),
  ]);
  return { data: page.results.map(hubUser), total: (counted.results[0] && counted.results[0].total) || 0 };
}

async function userDetail(env, email) {
  const row = await env.DB.prepare(USER_ONE).bind(email).first();
  if (!row) throw new Refusal(404, "unknown user");
  return { ...hubUser(row), sessions: [], recent_runs: [] };
}

/** { reason } with line breaks allowed (geoai.id takes it from a textarea), other control characters not. */
function reason(body) {
  const r = body.reason;
  if (r === undefined || r === null) return null;
  if (typeof r !== "string") throw new Refusal(400, "reason must be a string");
  if (r.length > MAX_REASON) throw new Refusal(400, "reason must be at most " + MAX_REASON + " characters");
  if (CONTROL.test(r.replace(/[\t\n\r]/g, ""))) throw new Refusal(400, "reason must not contain control characters");
  return r.trim() || null;
}

/** The address can no longer ask for or verify a code, and its pass reads as signed out on the next visit. */
async function blockUser(env, email, why) {
  const [updated, , read] = await env.DB.batch([
    env.DB.prepare("UPDATE visitors SET blocked_at = ?, blocked_reason = ? WHERE email = ?").bind(Date.now(), why, email),
    // Guarded, so blocking an unknown address leaves its pending code alone.
    env.DB.prepare("DELETE FROM codes WHERE email = ?1 AND EXISTS (SELECT 1 FROM visitors WHERE email = ?1)").bind(email),
    env.DB.prepare(USER_ONE).bind(email),
  ]);
  if (!updated.meta.changes) throw new Refusal(404, "unknown user");
  return { ok: true, user: hubUser(read.results[0]) };
}

async function unblockUser(env, email) {
  const [updated, read] = await env.DB.batch([
    env.DB.prepare("UPDATE visitors SET blocked_at = NULL, blocked_reason = NULL WHERE email = ?").bind(email),
    env.DB.prepare(USER_ONE).bind(email),
  ]);
  if (!updated.meta.changes) throw new Refusal(404, "unknown user");
  return { ok: true, user: hubUser(read.results[0]) };
}

/**
 * Erase the address: its pending code, the offers it sent that geoai.id has not collected yet (by form email or
 * by the signed-in address), and the visitor row. The pass in its browser then reads as signed out.
 */
async function deleteUser(env, email) {
  const known = "EXISTS (SELECT 1 FROM visitors WHERE email = ?1)";
  const [, offers, user] = await env.DB.batch([
    env.DB.prepare("DELETE FROM codes WHERE email = ?1 AND " + known).bind(email),
    env.DB.prepare("DELETE FROM contributions WHERE (email = ?1 OR visitor = ?1) AND " + known).bind(email),
    env.DB.prepare("DELETE FROM visitors WHERE email = ?").bind(email),
  ]);
  if (!user.meta.changes) throw new Refusal(404, "unknown user");
  return { ok: true, deleted: { sessions: 0, pending_leads: offers.meta.changes || 0 } };
}
