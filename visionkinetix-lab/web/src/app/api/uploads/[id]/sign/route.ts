import { z } from "zod";
import { q } from "@/lib/db";
import { Fail, body, route } from "@/lib/http";
import { partCount } from "@/lib/storage";
import { uploadFor } from "@/lib/uploads";

export const POST = route<{ id: string }>(async (req, { id }) => {
  const { row, u, st } = await uploadFor(id), { parts } = await body(req, z.object({ parts: z.array(z.number().int().min(1)).min(1).max(50) }));
  if (!st.sign) throw new Fail(409, "This upload goes through the server.");
  if (parts.some((n) => n > partCount(u.size_bytes, u.part_size))) throw new Fail(400, "No such part.");
  await q("update uploads set updated_at = now() where id = $1", [row.id]);
  return { urls: await st.sign(u, parts) };
});
