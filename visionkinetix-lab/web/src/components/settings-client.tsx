"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/client";
import { Problem } from "./form";

export function InviteButton({ id, name }: { id: string; name: string }) {
  const [code, setCode] = useState<string | null>(null), [err, setErr] = useState<string | null>(null);
  return <div>{code ? <p>Give {name} this code: <b className="num text-xl" data-testid="invite">{code}</b><span className="block text-sm text-dim">Works once, for 3 days. They enter it at &quot;I have an invite code&quot; on the start page.</span></p> : <button className="btn-line" onClick={() => api<{ code: string }>(`/api/athletes/${id}/invite`, "POST").then((r) => setCode(r.code), (e) => setErr(e.message))}>Create invite code</button>}<Problem>{err}</Problem></div>;
}

export function SwitchAthlete({ list, current }: { list: { id: string; name: string }[]; current: string }) {
  const router = useRouter();
  return <select className="field max-w-xs" aria-label="Athlete" value={current} onChange={(e) => api(`/api/athletes/${e.target.value}/select`, "POST").then(() => router.refresh())}>{list.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</select>;
}

export function DangerButton({ url, label, ask, to }: { url: string; label: string; ask: string; to: string }) {
  const [busy, setBusy] = useState(false), [err, setErr] = useState<string | null>(null), router = useRouter();
  return <div><button className="btn-line border-red text-red2" disabled={busy} onClick={async () => { if (!confirm(ask)) return; setBusy(true); try { await api(url, "DELETE"); router.push(to); router.refresh(); } catch (e) { setErr((e as Error).message); setBusy(false); } }}>{label}</button><Problem>{err}</Problem></div>;
}

export function SignOut() {
  const router = useRouter();
  return <button className="btn-line" onClick={() => api("/api/auth/logout", "POST").then(() => { router.push("/"); router.refresh(); })}>Sign out</button>;
}
