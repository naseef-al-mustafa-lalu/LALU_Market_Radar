// Contacts > Apollo "Approve" (enrich) and the Review tab's "check now" buttons (check mode, free, optionally one person) -> starts the "Apollo lookup" GitHub workflow now in enrich mode (with the waterfall), so approved people are looked up at once instead of waiting for a hand-started run.
// Same pattern as neverbounce-trigger: the GitHub token lives only in this function's secrets, and callers must be signed in AND on the allowed_users list.
import { createClient } from "npm:@supabase/supabase-js@2.45.4";
import { startJob } from "../_shared/start-job.ts";

const cors = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, content-type, apikey, x-client-info",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};
const reply = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { ...cors, "Content-Type": "application/json" } });

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers: cors });
  const supa = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_ANON_KEY")!, {
    global: { headers: { Authorization: req.headers.get("Authorization") ?? "" } },
  });
  const { data, error } = await supa.rpc("am_i_commercial");
  if (error || data !== true) return reply({ error: "Not authorised" }, 403);
  let cap = 200, mode = "enrich", only = "";
  try {
    const b = await req.json();
    cap = Math.max(1, Math.min(1000, Math.floor(Number(b?.cap) || 200)));
    if (b?.mode === "check") mode = "check";   // check = free: verifies approved people and pulls emails already revealed in Apollo, no credits
    only = typeof b?.only === "string" ? b.only.replace(/[\r\n]/g, " ").trim().slice(0, 120) : "";
  } catch (_) { /* no body: the defaults */ }
  const started = await startJob("apollo", "apollo.yml", { mode, waterfall: mode === "enrich" ? "1" : "0", cap: String(cap), only });   // n8n or GitHub, by the switch
  if (!started.ok) return reply({ error: started.error }, started.status);
  return reply({ ok: true, cap, mode, only });
});
