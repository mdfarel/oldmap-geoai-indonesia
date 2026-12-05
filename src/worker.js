// Static assets serve everything that exists. This Worker only runs on misses:
// tiles outside a map's footprint were never written, so answer them with a transparent tile.
const EMPTY = Uint8Array.from(atob("UklGRiIAAABXRUJQVlA4TBUAAAAv/8A/EAcQEREAUKT//ymi/6n//QcA"), (c) => c.charCodeAt(0));

export default {
  async fetch(request) {
    const { pathname } = new URL(request.url);
    if (pathname.startsWith("/tiles/") && pathname.endsWith(".webp")) {
      return new Response(EMPTY, {
        headers: { "content-type": "image/webp", "cache-control": "public, max-age=604800" },
      });
    }
    return new Response("Halaman tidak ditemukan.", {
      status: 404,
      headers: { "content-type": "text/plain; charset=utf-8" },
    });
  },
};
