import { one, q, tx } from "@/lib/db";
import { filmOpen, limits } from "@/lib/config";
import { Fail, body, confirmed, filmFor, limit, route } from "@/lib/http";
import { claimFilm } from "@/lib/quota";
import { BeginUpload } from "@/lib/schemas";
import { partCount, storage, storageNamed } from "@/lib/storage";

type Row = { id: string; adapter: string; storage_key: string; provider_upload_id: string | null; fingerprint: string; size_bytes: string; part_size: string; completed_at: string | null };

/** Start an upload, or pick up where the same file left off. */
export const POST = route<{ id: string }>(async (req, { id }) => {
  const who = await confirmed();
  if (!filmOpen()) throw new Fail(503, "Film isn't open yet.", "film_closed");
  const { film } = await filmFor(id), b = await body(req, BeginUpload);
  if (!["awaiting_file", "uploading"].includes(film.status)) throw new Fail(409, "This film already has its file.", "has_file");
  let u = await one<Row>("select * from uploads where film_id = $1", [id]);
  if (u && (u.fingerprint !== b.fingerprint || Number(u.size_bytes) !== b.size)) {          // a different file: drop the old parts
    await storageNamed(u.adapter).remove(`films/${id}`, { ...u, size_bytes: Number(u.size_bytes), part_size: Number(u.part_size) });
    await q("delete from uploads where id = $1", [u.id]); u = null;
  }
  const st = u ? storageNamed(u.adapter) : storage();
  if (!u) {
    if (b.size > limits().gb * 1e9) throw new Fail(413, `Films can be up to ${limits().gb} GB. Export this one at 1080p and it will fit.`, "too_big");
    await limit(`upload:${who.id}`, 60, 1440); await claimFilm(who.id, id);
    const key = `films/${id}/source`, part = st.partSize(b.size);
    u = await tx(async (c) => {
      await c.query("select pg_advisory_xact_lock(hashtextextended('film space', 7))");      // two films can't both be promised the last of the disk
      const owed = (await c.query("select coalesce(sum(u.size_bytes - (select coalesce(sum(p.size_bytes), 0) from upload_parts p where p.upload_id = u.id)), 0)::text as n from uploads u where u.completed_at is null and u.adapter = $1", [st.name])).rows[0].n;
      const ref = await st.begin(key, b.size, Number(owed));
      return (await c.query<Row>("insert into uploads (film_id, adapter, storage_key, provider_upload_id, filename, fingerprint, size_bytes, part_size) values ($1,$2,$3,$4,$5,$6,$7,$8) returning *", [id, st.name, key, ref, b.name, b.fingerprint, b.size, part])).rows[0];
    });
    await q("update films set status = 'uploading', size_bytes = $2, start_s = $3 where id = $1", [id, b.size, b.start_s]);
  }
  const size = Number(u!.size_bytes), part = Number(u!.part_size);
  const have = st.list ? (await st.list({ ...u!, size_bytes: size, part_size: part })).map((p) => p.n) : (await q<{ n: number }>("select n from upload_parts where upload_id = $1 order by n", [u!.id])).map((r) => r.n);
  return { upload_id: u!.id, mode: st.name, part_size: part, parts: partCount(size, part), have };
});
