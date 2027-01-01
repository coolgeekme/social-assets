import { Readable } from "node:stream";
import { one } from "@/lib/db";
import { Fail, filmFor, route } from "@/lib/http";
import { storage } from "@/lib/storage";

export const GET = route<{ id: string; sid: string }>(async (_req, p) => {
  await filmFor(p.id);
  const r = /^\d+$/.test(p.sid) ? await one<{ image_key: string }>("select image_key from candidates where film_id = $1 and sid = $2", [p.id, Number(p.sid)]) : null;
  const s = r && (await storage().read(r.image_key));
  if (!s) throw new Fail(404, "This photo has been deleted.");
  return new Response(Readable.toWeb(s) as ReadableStream, { headers: { "content-type": "image/jpeg", "cache-control": "private, no-store" } });
});
