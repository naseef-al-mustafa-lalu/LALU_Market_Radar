// lead-stage:start (tests/test_deal_lead_logic.py runs this block and dealLeads under node)
const qualifiedStage = (stages: any[]): any | null => { const by = (l: string) => stages.find((x: any) => String(x.label).trim().toLowerCase() === l); return by("qualified") ?? by("progressed to sales") ?? null; };

// The leads a new deal can be linked to: open, linked to the company or to the primary contact, and with no deal yet (a lead converts to one deal). The deal's lead source, converting touch, campaign and SDR are copied from this lead by HubSpot's "Deal attribution from primary lead" workflow.
async function dealLeads(companyId: string, contactId?: string) {
  const ids = new Set<string>();
  const from = [`/crm/v4/objects/companies/${companyId}/associations/leads?limit=100`, ...(contactId ? [`/crm/v4/objects/contacts/${contactId}/associations/leads?limit=100`] : [])];
  for (const path of from) { const a = await hs(path).catch(() => null); for (const x of a?.results ?? []) ids.add(String(x.toObjectId)); }
  if (!ids.size) return [];
  const list = [...ids].slice(0, 100);
  const [d, hasDeal, pipes] = await Promise.all([
    hs(`/crm/v3/objects/leads/batch/read`, { method: "POST", body: JSON.stringify({ properties: ["hs_lead_name", "hs_pipeline", "hs_pipeline_stage", "hs_lead_is_open_v2", "hs_createdate"], inputs: list.map((id) => ({ id })) }) }),
    hs(`/crm/v4/associations/leads/deals/batch/read`, { method: "POST", body: JSON.stringify({ inputs: list.map((id) => ({ id })) }) }),
    cached("pipelines:leads", () => hs(`/crm/v3/pipelines/leads`)).catch(() => null),
  ]);
  const withDeal = new Set<string>((hasDeal?.results ?? []).filter((r: any) => (r.to ?? []).length).map((r: any) => String(r.from?.id)));
  const stage = new Map<string, string>(), pipe = new Map<string, string>();
  for (const pl of pipes?.results ?? []) { pipe.set(String(pl.id), pl.label); for (const st of pl.stages ?? []) stage.set(String(st.id), st.label); }
  return (d?.results ?? []).filter((x: any) => String(x.properties?.hs_lead_is_open_v2) !== "false" && !withDeal.has(String(x.id)))
    .map((x: any) => ({ id: String(x.id), name: x.properties?.hs_lead_name ?? "Lead", pipeline: pipe.get(String(x.properties?.hs_pipeline)) ?? "", stage: stage.get(String(x.properties?.hs_pipeline_stage)) ?? "", created: x.properties?.hs_createdate ?? "" }))
    .sort((a: any, b: any) => String(b.created).localeCompare(String(a.created)));
}
// lead-stage:end

const calls: string[] = [];
const cached = async (_k: string, fn: () => Promise<any>) => fn();
const lead = (id: string, name: string, open: string, created: string, stage = "s1") => ({ id, properties: { hs_lead_name: name, hs_pipeline: "p1", hs_pipeline_stage: stage, hs_lead_is_open_v2: open, hs_createdate: created } });
async function hs(path: string, init: any = {}) {
  calls.push(path);
  if (path.startsWith("/crm/v4/objects/companies/9/associations/leads")) return { results: [{ toObjectId: 1 }, { toObjectId: 2 }, { toObjectId: 3 }] };
  if (path.startsWith("/crm/v4/objects/contacts/7/associations/leads")) return { results: [{ toObjectId: 3 }, { toObjectId: 4 }] };
  if (path === "/crm/v3/objects/leads/batch/read") { const want = new Set(JSON.parse(init.body).inputs.map((x: any) => x.id)); return { results: [lead("1", "Old open", "true", "2026-01-01"), lead("2", "Has a deal", "true", "2026-02-01"), lead("3", "Closed", "false", "2026-03-01"), lead("4", "New open", "true", "2026-04-01")].filter((l) => want.has(l.id)) }; }
  if (path === "/crm/v4/associations/leads/deals/batch/read") return { results: [{ from: { id: "2" }, to: [{ toObjectId: 55 }] }, { from: { id: "1" }, to: [] }] };
  if (path === "/crm/v3/pipelines/leads") return { results: [{ id: "p1", label: "Prospecting Pipeline", stages: [{ id: "s1", label: "New" }] }] };
  throw new Error("unexpected " + path);
}
const withContact = await dealLeads("9", "7"), companyOnly = await dealLeads("9");
console.log(JSON.stringify({ withContact: withContact.map((l: any) => [l.id, l.pipeline, l.stage]), companyOnly: companyOnly.map((l: any) => l.id), contactAsked: calls.filter((c) => c.includes("/contacts/7/")).length }));