// Settings > Contact audit: contacts held back from HubSpot because a person with the same or a similar name is already on the practice under another address. A person decides; the next push honours it.
let caRows = [], caView = "open";
async function renderContactAudit() {
  const box = $("ca-body"); if (!box.innerHTML) box.innerHTML = '<p class="text-sm text-slate-500">Loading…</p>';
  try { caRows = await fetchAll("contact_audit", "*", "found_at"); } catch (e) { box.innerHTML = `<p class="text-sm text-rose-700">${esc(e.message || e)}</p>`; return; }
  const open = caRows.filter(r => !r.decision), done = caRows.filter(r => r.decision), show = caView === "open" ? open : done;
  let names = new Map();
  try { const ods = [...new Set(show.map(r => r.ods_code).filter(Boolean))]; for (let i = 0; i < ods.length; i += 100) { const { data } = await db.from("gp_practices").select("ods_code,name").in("ods_code", ods.slice(i, i + 100)); (data || []).forEach(p => names.set(p.ods_code, p.name)); } } catch (e) { /* names are a convenience */ }
  const tab = (k, label, n) => `<button data-ca-view="${k}" class="px-3 py-1 rounded-md ${caView === k ? "bg-white shadow-sm" : "text-slate-500"}">${label} (${n.toLocaleString()})</button>`;
  box.innerHTML = `<div class="flex flex-wrap items-center justify-between gap-2"><h2 class="font-bold">Contact audit <span class="text-xs font-normal text-slate-500">Contacts held back because the same person, or someone with a similar name, is already on the practice in HubSpot under another address. Nothing is created until you decide.</span></h2>
      <div class="flex rounded-lg bg-slate-100 p-0.5 text-sm">${tab("open", "To decide", open.length)}${tab("done", "Decided", done.length)}</div></div>
    <div class="mt-3 space-y-3">${show.length ? show.map(r => caCard(r, names)).join("") : `<p class="text-sm text-slate-500">${caView === "open" ? "Nothing waiting for a decision." : "No decisions yet."}</p>`}</div>`;
  box.querySelectorAll("[data-ca-view]").forEach(b => b.onclick = () => { caView = b.dataset.caView; renderContactAudit(); });
  box.querySelectorAll("[data-ca]").forEach(b => b.onclick = () => caDecide(b.dataset.id, b.dataset.ca, b.dataset.contact || null));
}
function caCard(r, names) {
  const c = Array.isArray(r.candidates) ? r.candidates : [], n = names.get(r.ods_code);
  const head = `<div class="font-semibold">${esc(r.atlas_name || "Unnamed")} <span class="font-normal text-slate-600">${esc(r.atlas_email || "")}</span></div><div class="text-xs text-slate-500">${esc(n || "")} ${esc(r.ods_code || "")} · ${r.reason === "several" ? "more than one HubSpot contact matches" : "a similar name is already on the practice"}</div>`;
  const cands = c.map(x => `<div class="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-slate-50 px-3 py-2 text-sm"><div><a class="font-semibold text-lalu-teal-700 hover:underline" target="_blank" rel="noopener" href="${hsUrl("0-1", x.id)}">${esc(x.name || "HubSpot contact")}</a> <span class="text-slate-600">${esc(x.email || "no email")}</span> <span class="text-xs text-slate-500">${esc(x.how || "")}</span></div>
      ${r.decision ? "" : `<button data-ca="same" data-id="${esc(r.id)}" data-contact="${esc(x.id)}" class="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-semibold hover:bg-slate-100">Same person, link to this one</button>`}</div>`).join("");
  const state = r.decision ? `<div class="mt-2 text-xs text-slate-600">${{ same: "Same person: linked to HubSpot contact " + esc(r.decision_contact || ""), different: "Different person: created as a new contact", dismissed: "Left alone" }[r.decision]} by ${esc(r.decided_by || "")} on ${esc((r.decided_at || "").slice(0, 10))}${r.applied_at ? ", applied" : ", waiting for the next push"}</div>` : `<div class="mt-2 flex flex-wrap gap-2"><button data-ca="different" data-id="${esc(r.id)}" class="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-semibold hover:bg-slate-100">Different person, create a new contact</button><button data-ca="dismissed" data-id="${esc(r.id)}" class="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-semibold hover:bg-slate-100">Leave it alone</button></div>`;
  return `<div class="rounded-xl border border-slate-200 p-3">${head}<div class="mt-2 space-y-1.5">${cands}</div>${state}</div>`;
}
async function caDecide(id, decision, contact) {
  const who = ((await db.auth.getUser()).data.user || {}).email || "";
  const { error } = await db.from("contact_audit").update({ decision, decision_contact: contact, decided_by: who, decided_at: new Date().toISOString() }).eq("id", id);
  if (error) { alert("Not saved: " + (error.message || error)); return; }
  renderContactAudit();
}
