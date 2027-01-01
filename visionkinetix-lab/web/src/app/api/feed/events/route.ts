import { q } from "@/lib/db";
import { athlete, body, route } from "@/lib/http";
import { FeedEvent } from "@/lib/schemas";

export const POST = route(async (req) => {
  const { a } = await athlete(), b = await body(req, FeedEvent);
  await q("insert into feed_events (athlete_id, item_key, action) values ($1,$2,$3)", [a.id, b.key, b.action]);
});
