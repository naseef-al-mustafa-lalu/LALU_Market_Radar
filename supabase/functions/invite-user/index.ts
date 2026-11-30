// Admin › Users and teams › Invite person: sends the Supabase sign-in invite.
// The caller must be a super admin (checked with their own sign-in through am_i_super_admin). The person's role and access are
// saved first by the admin_invite database function; this only sends the email, using the service key held in this function's secrets.
import { createClient } from "npm:@supabase/supabase-js@2.45.4";

const cors = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, content-type, apikey, x-client-info",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};
const reply = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { ...cors, "Content-Type": "application/json" } });
const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[a-z]{2,}$/i;

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers: cors });
  if (req.method !== "POST") return reply({ error: "POST only" }, 405);
  const caller = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_ANON_KEY")!, {
    global: { headers: { Authorization: req.headers.get("Authorization") ?? "" } },
  });
  const { data: isSuper, error } = await caller.rpc("am_i_super_admin");
  if (error || isSuper !== true) return reply({ error: "Only a super admin can invite people" }, 403);
  const { email, redirect } = await req.json().catch(() => ({}));
  if (typeof email !== "string" || !EMAIL_RE.test(email)) return reply({ error: "Enter a valid email address" }, 400);
  const admin = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!);
  const { error: inviteErr } = await admin.auth.admin.inviteUserByEmail(email.toLowerCase(), typeof redirect === "string" ? { redirectTo: redirect } : undefined);
  if (inviteErr && !/already been registered/i.test(inviteErr.message)) return reply({ error: inviteErr.message }, 502);
  return reply({ ok: true, existing: !!inviteErr });   // existing: they already have an account and can sign in now
});
