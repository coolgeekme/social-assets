import { one } from "./db";
import { Fail, filmFor, parent } from "./http";
import { type Upload, storageNamed } from "./storage";

export async function uploadFor(id: string) {
  await parent();
  const r = /^[0-9a-f-]{36}$/.test(id) ? await one<{ id: string; film_id: string; adapter: string; storage_key: string; provider_upload_id: string | null; size_bytes: string; part_size: string; completed_at: string | null }>("select * from uploads where id = $1", [id]) : null;
  if (!r) throw new Fail(404, "Upload not found.");
  await filmFor(r.film_id);
  const u: Upload = { storage_key: r.storage_key, provider_upload_id: r.provider_upload_id, size_bytes: Number(r.size_bytes), part_size: Number(r.part_size) };
  return { row: r, u, st: storageNamed(r.adapter) };
}
