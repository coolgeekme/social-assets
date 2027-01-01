import { q } from "@/lib/db";
import { Fail, route } from "@/lib/http";
import { partBytes, partCount } from "@/lib/storage";
import { uploadFor } from "@/lib/uploads";

export const maxDuration = 300;

export const PUT = route<{ id: string; n: string }>(async (req, p) => {
  const { row, u, st } = await uploadFor(p.id), n = Number(p.n);
  if (!st.put) throw new Fail(409, "This upload goes straight to storage.");
  if (row.completed_at) throw new Fail(409, "This upload is already finished.", "done");
  if (!Number.isInteger(n) || n < 1 || n > partCount(u.size_bytes, u.part_size) || !req.body) throw new Fail(400, "No such part.");
  const part = await st.put(u, n, req.body, partBytes(u.size_bytes, u.part_size, n)), want = req.headers.get("x-part-sha256");
  if (want && want !== part.etag) throw new Fail(422, "Part was damaged on the way. It will be sent again.", "checksum");
  await q("insert into upload_parts (upload_id, n, size_bytes, etag) values ($1,$2,$3,$4) on conflict (upload_id, n) do update set etag = excluded.etag, size_bytes = excluded.size_bytes", [row.id, n, part.size_bytes, part.etag]);
  await q("update uploads set updated_at = now() where id = $1", [row.id]);
  return { n, sha256: part.etag };
});
