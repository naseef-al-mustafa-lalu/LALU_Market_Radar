// Starts an Atlas job for the trigger functions (Run sync now, NeverBounce, Apollo, patient load).
// Where it goes follows the switch in Atlas › Admin › Connections (public.job_runner): n8n -> the job's n8n webhook
// (N8N_WEBHOOK_BASE + N8N_WEBHOOK_KEY function secrets, ops/n8n/workflows); GitHub -> the GitHub workflow (GITHUB_TOKEN).
// Callers check the person is allowed first.
const REPO = "naseef-al-mustafa-lalu/LALU_Market_Radar";
export type StartResult = { ok: true; via: "n8n" | "github" } | { ok: false; status: number; error: string };

async function runner(): Promise<"github" | "n8n"> {   // the switch in Atlas › Admin › Connections (unreadable = GitHub)
  try {
    const url = Deno.env.get("SUPABASE_URL"), key = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
    const r = await fetch(`${url}/rest/v1/rpc/job_runner`, { method: "POST", headers: { apikey: key!, Authorization: `Bearer ${key}`, "Content-Type": "application/json" }, body: "{}" });
    return (await r.json()) === "n8n" ? "n8n" : "github";
  } catch (_) { return "github"; }
}

export async function startJob(job: string, workflow: string, inputs: Record<string, string> = {}): Promise<StartResult> {
  const base = Deno.env.get("N8N_WEBHOOK_BASE"), key = Deno.env.get("N8N_WEBHOOK_KEY");
  if ((await runner()) === "n8n") {
    if (!base || !key) return { ok: false, status: 500, error: "The jobs are set to run on n8n, but N8N_WEBHOOK_BASE and N8N_WEBHOOK_KEY are not set for this function" };
    const r = await fetch(`${base.replace(/\/+$/, "")}/atlas-${job}`, {
      method: "POST", headers: { "Content-Type": "application/json", "X-Atlas-Key": key }, body: JSON.stringify(inputs),
    }).catch((e) => ({ ok: false, status: 0, text: async () => String(e) }) as unknown as Response);
    if (!r.ok) return { ok: false, status: 502, error: `n8n refused the request (${r.status}): ${(await r.text()).slice(0, 200)}` };
    return { ok: true, via: "n8n" };
  }
  const token = Deno.env.get("GITHUB_TOKEN");
  if (!token) return { ok: false, status: 500, error: "GITHUB_TOKEN secret is not set for this function" };
  const r = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/${workflow}/dispatches`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}`, Accept: "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "lalu-market-radar", "Content-Type": "application/json" },
    body: JSON.stringify(Object.keys(inputs).length ? { ref: "main", inputs } : { ref: "main" }),
  });
  if (r.status !== 204) return { ok: false, status: 502, error: `GitHub refused the request (${r.status}): ${(await r.text()).slice(0, 200)}` };
  return { ok: true, via: "github" };
}
