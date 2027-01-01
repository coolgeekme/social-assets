import { q, tx } from "@/lib/db";
import { Fail, route } from "@/lib/http";
import { type Part, partBytes, partCount } from "@/lib/storage";
import { uploadFor } from "@/lib/uploads";

export const POST = route<{ id: string }>(async (_req, { id }) => {
  const { row, u, st } = await uploadFor(id);
  if (row.completed_at) return { ok: true };
  const parts: Part[] = st.list ? await st.list(u) : (await q<{ n: number; size_bytes: string; etag: string }>("select n, size_bytes, etag from upload_parts where upload_id = $1 order by n", [row.id])).map((p) => ({ ...p, size_bytes: Number(p.size_bytes) }));
  const want = partCount(u.size_bytes, u.part_size), ok = new Set(parts.filter((p) => p.size_bytes === partBytes(u.size_bytes, u.part_size, p.n)).map((p) => p.n));
  if (ok.size !== want) throw new Fail(409, `${want - ok.size} parts are still missing.`, "incomplete");
  await st.finish(u, parts);
  await tx(async (c) => {
    await c.query("update uploads set completed_at = now() where id = $1", [row.id]);
    await c.query("update films set status = 'queued', storage_key = $2, source_deleted_at = null where id = $1", [row.film_id, u.storage_key]);
    await c.query("insert into jobs (film_id, stage, message) values ($1, 'queued', 'Waiting for the analyzer') on conflict (film_id) do nothing", [row.film_id]);
  });
});
