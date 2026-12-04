// The clock for the automatic dashboard sync. GitHub's own schedule fires late, rarely or not at all, so a database job (pg_cron, every 5 minutes)
// calls this function; it asks the database whether a day and hour chosen in Atlas > Admin > Dashboards and syncs has begun without a sync since,
// and if so starts the "Dashboard sync" workflow. It does nothing when no sync is due, so calling it without signing in can only start a sync that is due.
// The GitHub token lives only in the project's function secrets (the same one the other trigger functions use).
import { createClient } from "npm:@supabase/supabase-js@2.45.4";

const REPO = "naseef-al-mustafa-lalu/LALU_Market_Radar";
const reply = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

Deno.serve(async () => {
  const token = Deno.env.get("GITHUB_TOKEN");
  if (!token) return reply({ error: "GITHUB_TOKEN secret is not set for this function" }, 500);
  const supa = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!);
  const runner = await supa.rpc("job_runner");
  if (runner.data === "n8n") return reply({ due: false, skipped: "scheduled jobs run on n8n" });   // the switch in Atlas > Admin > Connections
  const due = await supa.rpc("dashboard_sync_due");
  if (due.error) return reply({ error: "could not ask the database: " + due.error.message }, 500);
  if (due.data !== true) return reply({ due: false });
  // a run already queued or running (GitHub can hold a dispatched run in its queue for a while): never start a second one behind it
  const gh = { Authorization: `Bearer ${token}`, Accept: "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "lalu-market-radar" };
  // If GitHub's run list cannot be read, start the sync anyway: a missed sync is worse than a second run, and the workflow's concurrency
  // group makes a second run wait for the first (never two at once). The warning is kept in app_flags for Atlas > Admin.
  let listWarning = "";
  for (const status of ["queued", "in_progress", "waiting", "pending", "requested"]) {
    let n = 0;
    try {
      const q = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/dashboard-sync.yml/runs?status=${status}&per_page=1`, { headers: gh });
      if (!q.ok) { listWarning = `could not read GitHub's run list (${q.status})`; break; }
      n = (await q.json()).total_count || 0;
    } catch (e) { listWarning = `could not read GitHub's run list (${String(e).slice(0, 120)})`; break; }
    if (n > 0) {
      await supa.from("app_flags").upsert({ key: "dashboard_sync_dispatched", value: { at: new Date().toISOString() } });   // keep holding while it waits
      return reply({ due: true, started: false, waiting: status });
    }
  }
  // The HubSpot sync uses the same portal and its rate limit: while it runs the dashboard sync stays due and is tried again on the next call (no hold marker is set).
  for (const status of ["queued", "in_progress", "waiting", "pending", "requested"]) {
    try {
      const q = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/hubspot.yml/runs?status=${status}&per_page=1`, { headers: gh });
      if (!q.ok) break;
      if (((await q.json()).total_count || 0) > 0) return reply({ due: true, started: false, waiting: `HubSpot sync ${status}` });
    } catch (_) { break; }
  }
  const r = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/dashboard-sync.yml/dispatches`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}`, Accept: "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "lalu-market-radar", "Content-Type": "application/json" },
    body: JSON.stringify({ ref: "main" }),
  });
  if (r.status !== 204) return reply({ due: true, error: `GitHub refused the request (${r.status}): ${(await r.text()).slice(0, 200)}` }, 502);
  await supa.from("app_flags").upsert({ key: "dashboard_sync_dispatched", value: { at: new Date().toISOString(), ...(listWarning ? { warning: listWarning } : {}) } });   // holds off a second dispatch while the run is still queued
  return reply({ due: true, started: true, ...(listWarning ? { warning: listWarning } : {}) });
});
