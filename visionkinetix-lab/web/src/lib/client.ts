"use client";

export class ApiError extends Error { constructor(message: string, public status: number, public code?: string, public field?: string) { super(message); } }

export async function api<T = { ok: true }>(url: string, method = "GET", data?: unknown): Promise<T> {
  let r: Response;
  try { r = await fetch(url, { method, headers: data === undefined ? undefined : { "content-type": "application/json" }, body: data === undefined ? undefined : JSON.stringify(data) }); }
  catch { throw new ApiError("No connection. Check your internet and try again.", 0, "offline"); }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new ApiError(j.error ?? "Something broke. Try again.", r.status, j.code, j.field);
  return j as T;
}
