// Dashboard button -> starts the "HubSpot sync" GitHub workflow now. Same pattern as trigger-patient-load: the GitHub token lives only in this
// function's secrets, and callers must be signed in AND on the allowed_users list.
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
  const started = await startJob("hubspot", "hubspot.yml");   // n8n if configured, otherwise GitHub
  if (!started.ok) return reply({ error: started.error }, started.status);
  return reply({ ok: true });
});
