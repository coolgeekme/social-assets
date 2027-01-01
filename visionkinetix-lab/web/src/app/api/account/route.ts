import { endSession } from "@/lib/auth";
import { q } from "@/lib/db";
import { parent, route } from "@/lib/http";
import { storageNamed } from "@/lib/storage";

/** Deletes the parent account and everything under it. */
export const DELETE = route(async () => {
  const u = await parent();
  for (const f of await q<{ id: string; adapter: string | null; storage_key: string | null; provider_upload_id: string | null; size_bytes: number; part_size: number }>(
    "select f.id, u.adapter, u.storage_key, u.provider_upload_id, u.size_bytes, u.part_size from films f join athletes a on a.id = f.athlete_id left join uploads u on u.film_id = f.id where a.owner_id = $1", [u.id]))
    await storageNamed(f.adapter ?? process.env.STORAGE ?? "local").remove(`films/${f.id}`, f.storage_key ? { ...f, storage_key: f.storage_key } : null);
  await endSession();
  await q("delete from users where id in (select user_id from athletes where owner_id = $1 and user_id is not null)", [u.id]);
  await q("delete from users where id = $1", [u.id]);
});
