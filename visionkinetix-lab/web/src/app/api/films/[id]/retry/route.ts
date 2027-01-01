import { tx } from "@/lib/db";
import { Fail, filmFor, limit, parent, route } from "@/lib/http";

export const POST = route<{ id: string }>(async (_req, { id }) => {
  await parent();
  const { film } = await filmFor<{ storage_key: string | null; provider: string | null }>(id);
  if (film.status !== "failed") throw new Fail(409, "Only a failed film can be tried again.");
  await limit(`retry:${id}`, 5, 1440);
  const has = film.storage_key || film.provider === "dropbox" || film.provider === "google_drive";
  await tx(async (c) => {
    if (has) {
      await c.query("update jobs set state = 'queued', attempts = 0, run_after = now(), error = null, error_code = null, progress = 0, stage = 'queued', message = 'Waiting for the analyzer', cleanup = null where film_id = $1", [id]);
      await c.query("update films set status = 'queued' where id = $1", [id]);
    } else {                                    // our copy is already deleted, so the file has to come again
      await c.query("delete from jobs where film_id = $1", [id]);
      await c.query("delete from uploads where film_id = $1", [id]);
      await c.query("update films set status = 'awaiting_file' where id = $1", [id]);
    }
  });
  return { needs_file: !has };
});
