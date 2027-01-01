import { tx } from "@/lib/db";
import { Fail, body, filmFor, parent, route } from "@/lib/http";
import { Confirm } from "@/lib/schemas";

/** One-time player confirmation. Picked photos become anchors; the rest shown are ruled out. */
export const POST = route<{ id: string }>(async (req, { id }) => {
  await parent();
  const { film } = await filmFor(id), b = await body(req, Confirm);
  if (film.status !== "needs_confirmation") throw new Fail(409, "This film isn't waiting for you.");
  if (!b.yes.length && !b.none) throw new Fail(400, "Tap at least one photo, or choose \"Not in any of these\".");
  await tx(async (c) => {
    await c.query("update candidates set verdict = case when sid = any($2::int[]) then 1 else -1 end where film_id = $1", [id, b.none ? [] : b.yes]);
    await c.query("update jobs set state = 'queued', run_after = now(), attempts = 0, message = 'Finishing with your answer' where film_id = $1", [id]);
    await c.query("update films set status = 'processing' where id = $1", [id]);
  });
});
