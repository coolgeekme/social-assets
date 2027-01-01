import { one, q } from "@/lib/db";
import { filmFor, parent, route } from "@/lib/http";
import { film as load } from "@/lib/queries";
import { storageNamed } from "@/lib/storage";

type P = { id: string };

export const GET = route<P>(async (_req, { id }) => { await filmFor(id); return load(id); });

/** Stops any work in progress and removes the film, its temporary files and its results. */
export const DELETE = route<P>(async (_req, { id }) => {
  await parent(); await filmFor(id);
  await q("delete from film_uses where film_id = $1 and not exists (select 1 from jobs where film_id = $1)", [id]);      // never analyzed, so it doesn't count
  await q("update jobs set state = 'canceled' where film_id = $1", [id]);
  const u = await one<{ adapter: string; storage_key: string; provider_upload_id: string | null; size_bytes: number; part_size: number }>("select * from uploads where film_id = $1", [id]);
  await storageNamed(u?.adapter ?? process.env.STORAGE ?? "local").remove(`films/${id}`, u);
  await q("delete from films where id = $1", [id]);      // the worker's janitor clears its own scratch folder for films that are gone
});
