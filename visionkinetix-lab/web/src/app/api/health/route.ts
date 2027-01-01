import { one } from "@/lib/db";

export const dynamic = "force-dynamic";

/** For the host's uptime check. 503 when the database is unreachable. `analyzer` is whether one has checked in lately. */
export async function GET() {
  try {
    const r = await one<{ analyzer: boolean }>("select exists (select 1 from workers where seen_at > now() - interval '3 minutes') as analyzer");
    return Response.json({ ok: true, analyzer: r!.analyzer }, { headers: { "cache-control": "no-store" } });
  } catch { return Response.json({ ok: false }, { status: 503, headers: { "cache-control": "no-store" } }); }
}
