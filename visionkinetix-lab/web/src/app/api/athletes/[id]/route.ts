import { one, q } from "@/lib/db";
import { Fail, body, parent, route } from "@/lib/http";
import { Athlete } from "@/lib/schemas";
import { storageNamed } from "@/lib/storage";

type P = { id: string };
const own = async (uid: string, id: string) => {
  if (!/^[0-9a-f-]{36}$/.test(id) || !(await one("select 1 from athletes where id = $1 and owner_id = $2", [id, uid]))) throw new Fail(404, "Athlete not found.");
};

export const PATCH = route<P>(async (req, { id }) => {
  const u = await parent(); await own(u.id, id);
  const b = await body(req, Athlete);
  await q("update athletes set name=$2, sport=$3, position=$4, level=$5, jersey_number=$6, shoe_color=$7, sleeve=$8, wristband=$9, other_cue=$10 where id=$1",
    [id, b.name, b.sport, b.position, b.level, b.jersey_number, b.shoe_color, b.sleeve, b.wristband, b.other_cue]);
});

/** Removes the athlete, every film still on disk, every assessment, and their login. */
export const DELETE = route<P>(async (_req, { id }) => {
  const u = await parent(); await own(u.id, id);
  for (const f of await q<{ id: string; adapter: string | null; storage_key: string | null; provider_upload_id: string | null; size_bytes: number; part_size: number }>(
    "select f.id, u.adapter, u.storage_key, u.provider_upload_id, u.size_bytes, u.part_size from films f left join uploads u on u.film_id = f.id where f.athlete_id = $1", [id]))
    await storageNamed(f.adapter ?? process.env.STORAGE ?? "local").remove(`films/${f.id}`, f.storage_key ? { ...f, storage_key: f.storage_key } : null);
  await q("delete from users where id = (select user_id from athletes where id = $1)", [id]);
  await q("delete from athletes where id = $1", [id]);
});
