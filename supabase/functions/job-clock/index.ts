// The clock for the scheduled Atlas jobs (HubSpot sync, pipeline, Apollo, patients, workflow-log archive). GitHub's own schedule fires late, rarely or not at all, so a database job
// (pg_cron, every 5 minutes) calls this function; it asks the database which jobs are due (public.due_jobs: the slot has come and the last start is older than it) and starts each one's
// workflow on main. A job is claimed (its last start recorded) before it is started and the claim is given back if GitHub refuses, so it is never started twice for one slot and never lost.
// It stands down when the jobs run on n8n (Atlas > Admin > Connections). The GitHub token lives only in the project's function secrets.
import { createClient } from "npm:@supabase/supabase-js@2.45.4";

const REPO = "naseef-al-mustafa-lalu/LALU_Market_Radar";
const reply = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

Deno.serve(async () => {
  const token = Deno.env.get("GITHUB_TOKEN");
  if (!token) return reply({ error: "GITHUB_TOKEN secret is not set for this function" }, 500);
  const supa = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!);
  const runner = await supa.rpc("job_runner");
  if (runner.data === "n8n") return reply({ started: [], skipped: "scheduled jobs run on n8n" });
  const due = await supa.rpc("due_jobs");
  if (due.error) return reply({ error: "could not ask the database: " + due.error.message }, 500);
  const names: string[] = due.data || [];
  const started: string[] = [], failed: Record<string, string> = {};
  for (const name of names) {
    const row = await supa.from("scheduled_jobs").select("workflow,last_dispatch").eq("name", name).single();
    if (row.error || !row.data) { failed[name] = "job not found"; continue; }
    const before = row.data.last_dispatch as string | null;
    const claim = supa.from("scheduled_jobs").update({ last_dispatch: new Date().toISOString(), updated_at: new Date().toISOString() }).eq("name", name);
    const claimed = await (before === null ? claim.is("last_dispatch", null) : claim.eq("last_dispatch", before)).select("name");
    if (claimed.error || !claimed.data || claimed.data.length === 0) continue;   // another call took it
    const r = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/${row.data.workflow}/dispatches`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, Accept: "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "lalu-market-radar", "Content-Type": "application/json" },
      body: JSON.stringify({ ref: "main" }),
    });
    if (r.status === 204) { started.push(name); continue; }
    failed[name] = `GitHub refused the request (${r.status}): ${(await r.text()).slice(0, 160)}`;
    await supa.from("scheduled_jobs").update({ last_dispatch: before }).eq("name", name);   // give the claim back: the next call tries again
  }
  return reply({ started, failed }, Object.keys(failed).length ? 502 : 200);
});
