"use client";
import { RotateCw, Trash2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/client";
import { Problem } from "./form";

export function FilmActions({ id, retry, busy: working }: { id: string; retry?: boolean; busy?: boolean }) {
  const [busy, setBusy] = useState(false), [err, setErr] = useState<string | null>(null), router = useRouter();
  const act = async (fn: () => Promise<unknown>, to?: string) => { setBusy(true); setErr(null); try { await fn(); if (to) router.push(to); router.refresh(); } catch (e) { setErr((e as Error).message); } setBusy(false); };
  return (
    <div className="space-y-3"><div className="flex flex-wrap gap-3">
      {retry && <button className="btn-red" disabled={busy} onClick={() => void act(() => api(`/api/films/${id}/retry`, "POST"))}><RotateCw aria-hidden className="size-4" />Try again</button>}
      <button className="btn-text" disabled={busy} onClick={() => { if (confirm(working ? "Stop the analysis and delete this film?" : "Delete this film and its report? Skills and training will update without it.")) void act(() => api(`/api/films/${id}`, "DELETE"), "/film"); }}><Trash2 aria-hidden className="size-4" />{working ? "Stop and delete" : "Delete film and report"}</button>
    </div><Problem>{err}</Problem></div>
  );
}
