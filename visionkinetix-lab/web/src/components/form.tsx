"use client";
import { useRouter } from "next/navigation";
import { type ReactNode, useState } from "react";
import { ApiError } from "@/lib/client";

export function Field({ label, hint, children }: { label: string; hint?: ReactNode; children: ReactNode }) {
  return <label className="block"><span className="mb-1.5 block text-sm font-bold">{label}</span>{children}{hint && <span className="mt-1.5 block text-sm text-dim">{hint}</span>}</label>;
}

/** Runs the action, shows its error next to the button, and keeps the button busy until the next page is ready. */
export function useSubmit(fn: (f: FormData) => Promise<string | void>) {
  const [busy, setBusy] = useState(false), [error, setError] = useState<string | null>(null), router = useRouter();
  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault(); setBusy(true); setError(null);
    try { const to = await fn(new FormData(e.currentTarget)); if (to) { router.push(to); router.refresh(); } else { router.refresh(); setBusy(false); } }
    catch (x) { setError(x instanceof ApiError ? x.message : "Something broke. Try again."); setBusy(false); }
  }
  return { busy, error, onSubmit, setError };
}

export function Problem({ children }: { children: ReactNode }) {
  return children ? <p role="alert" className="rounded-sm border border-red bg-red/10 px-3 py-2 text-sm">{children}</p> : null;
}
