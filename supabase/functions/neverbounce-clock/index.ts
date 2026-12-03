// The clock for the NeverBounce check. GitHub's own schedule fires late, rarely or not at all (a check that starts after 09:00 UK is skipped by design),
// so a database job (pg_cron, every 5 minutes) calls this function; it asks the database whether today is a day ticked in Atlas > Contacts > Settings,
// the UK time is between 06:00 and 09:00 and the check has not been started today, and if so starts the "NeverBounce check" workflow.
// It does nothing when no check is due, so calling it without signing in can only start a check that is due. The GitHub token lives only in the project's function secrets.
import { createClient } from "npm:@supabase/supabase-js@2.45.4";

const REPO = "naseef-al-mustafa-lalu/LALU_Market_Radar";
const reply = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

Deno.serve(async () => {
  const token = Deno.env.get("GITHUB_TOKEN");
  if (!token) return reply({ error: "GITHUB_TOKEN secret is not set for this function" }, 500);
  const supa = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!);
  const runner = await supa.rpc("job_runner");
  if (runner.data === "n8n") return reply({ due: false, skipped: "scheduled jobs run on n8n" });   // the switch in Atlas > Admin > Connections
  const due = await supa.rpc("neverbounce_due");
  if (due.error) return reply({ error: "could not ask the database: " + due.error.message }, 500);
  if (due.data !== true) return reply({ due: false });
  const r = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/neverbounce.yml/dispatches`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}`, Accept: "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "lalu-market-radar", "Content-Type": "application/json" },
    body: JSON.stringify({ ref: "main" }),
  });
  if (r.status !== 204) return reply({ due: true, error: `GitHub refused the request (${r.status}): ${(await r.text()).slice(0, 200)}` }, 502);
  await supa.from("app_flags").upsert({ key: "neverbounce_dispatched", value: { at: new Date().toISOString() } });   // one start a day: nothing more is due until tomorrow
  return reply({ due: true, started: true });
});
