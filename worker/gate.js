// Daily Grind course gate (Cloudflare Worker).
// The website sends a student or staff ID; this Worker answers {ok:true|false}.
// The ID list lives only in the Worker secret ROSTER (IDs separated by commas, spaces or new lines).
// IDs are not stored or logged.
const ORIGINS = ["https://tina7s2688.github.io", "http://127.0.0.1:8790", "http://localhost:8790"];

export default {
  async fetch(request, env) {
    const origin = request.headers.get("Origin") || "";
    const cors = {
      "Access-Control-Allow-Origin": ORIGINS.includes(origin) ? origin : ORIGINS[0],
      "Access-Control-Allow-Methods": "POST, OPTIONS",
      "Access-Control-Allow-Headers": "Content-Type",
      "Vary": "Origin",
    };
    if (request.method === "OPTIONS") return new Response(null, { headers: cors });
    if (request.method !== "POST") return new Response("POST only", { status: 405, headers: cors });
    let id = "";
    try { id = String((await request.json()).id || "").trim().toUpperCase(); } catch { /* empty body */ }
    const roster = new Set(String(env.ROSTER || "").toUpperCase().split(/[\s,;]+/).filter(Boolean));
    const ok = id.length > 0 && id.length <= 20 && roster.has(id);
    return new Response(JSON.stringify({ ok }), { headers: { ...cors, "Content-Type": "application/json" } });
  },
};
