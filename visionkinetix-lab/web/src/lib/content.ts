import type { Skill } from "./sports";

/**
 * Keeps the training catalogue honest and fresh. Only YouTube's own metadata endpoints are used: nothing is downloaded.
 *   verify  = oEmbed, no key. Confirms each video still exists and allows embedding.
 *   refresh = YouTube Data API v3 (free quota, needs YOUTUBE_API_KEY). Looks for new uploads, but only on channels a
 *             person already put in the catalogue, so an algorithm never introduces a stranger's channel to a minor.
 */
export type Db = { query(text: string, values?: unknown[]): Promise<{ rows: Record<string, unknown>[] }> };
type Fetch = (url: string) => Promise<Response>;

const API = "https://www.googleapis.com/youtube/v3/";
const seconds = (iso: string) => { const m = /^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$/.exec(iso); return m ? Number(m[1] ?? 0) * 3600 + Number(m[2] ?? 0) * 60 + Number(m[3] ?? 0) : 0; };

/** Skills a title is clearly about. No match means we don't add it. */
export function skillsIn(title: string, skills: Skill[]): string[] {
  const t = ` ${title.toLowerCase().replace(/[^a-z0-9 -]+/g, " ").replace(/\s+/g, " ")} `;
  return skills.filter((s) => s.keywords?.some((k) => t.includes(` ${k}`))).map((s) => s.id).slice(0, 3);
}

export async function verify(db: Db, get: Fetch = fetch, limit = 200): Promise<{ ok: number; blocked: number; unreachable: number }> {
  const out = { ok: 0, blocked: 0, unreachable: 0 }, { rows } = await db.query("select youtube_id from content order by checked_at nulls first limit $1", [limit]);
  for (const { youtube_id: id } of rows) {
    let r: Response;
    try { r = await get(`https://www.youtube.com/oembed?format=json&url=${encodeURIComponent(`https://www.youtube.com/watch?v=${id}`)}`); } catch { out.unreachable++; continue; }
    if (r.ok) { const j = (await r.json()) as { title: string; author_name: string }; await db.query("update content set embeddable = true, title = $2, channel = $3, checked_at = now() where youtube_id = $1", [id, j.title, j.author_name]); out.ok++; }
    else if ([400, 401, 403, 404].includes(r.status) && !r.headers.get("x-proxy-error")) { await db.query("update content set embeddable = false, checked_at = now() where youtube_id = $1", [id]); out.blocked++; }
    else out.unreachable++;
  }
  return out;
}

type Item = { id: string; snippet: { title: string; channelId: string; channelTitle: string; liveBroadcastContent?: string }; status: { embeddable: boolean; privacyStatus: string }; contentDetails: { duration: string } };

export async function refresh(db: Db, key: string, skills: Skill[], get: Fetch = fetch): Promise<{ channels: number; added: number }> {
  const call = async <T>(path: string, q: Record<string, string>) => { const r = await get(`${API}${path}?${new URLSearchParams({ ...q, key })}`); if (!r.ok) throw new Error(`YouTube API ${path}: ${r.status}`); return (await r.json()) as T; };
  const videos = async (ids: string[]) => { const o: Item[] = []; for (let i = 0; i < ids.length; i += 50) o.push(...(await call<{ items: Item[] }>("videos", { part: "snippet,status,contentDetails", id: ids.slice(i, i + 50).join(",") })).items); return o; };
  const { rows } = await db.query("select youtube_id from content where source = 'seed'"), have = new Set((await db.query("select youtube_id from content")).rows.map((r) => String(r.youtube_id)));
  const channels = [...new Set((await videos(rows.map((r) => String(r.youtube_id)))).filter((v) => v.status.embeddable).map((v) => v.snippet.channelId))]; let added = 0;
  for (let i = 0; i < channels.length; i += 50) {
    const ch = await call<{ items: { contentDetails: { relatedPlaylists: { uploads: string } } }[] }>("channels", { part: "contentDetails", id: channels.slice(i, i + 50).join(",") });
    for (const c of ch.items) {
      const up = await call<{ items: { contentDetails: { videoId: string }; snippet: { title: string } }[] }>("playlistItems", { part: "snippet,contentDetails", maxResults: "25", playlistId: c.contentDetails.relatedPlaylists.uploads }).catch(() => ({ items: [] }));
      const fresh = up.items.filter((x) => !have.has(x.contentDetails.videoId) && skillsIn(x.snippet.title, skills).length).map((x) => x.contentDetails.videoId);
      for (const v of fresh.length ? await videos(fresh) : []) {
        const s = seconds(v.contentDetails.duration);
        if (!v.status.embeddable || v.status.privacyStatus !== "public" || s < 10 || s > 1800 || (v.snippet.liveBroadcastContent ?? "none") !== "none") continue;
        have.add(v.id); added++;
        await db.query("insert into content (youtube_id, kind, title, channel, skills, source, embeddable, checked_at) values ($1,$2,$3,$4,$5,'youtube_api',true,now()) on conflict (youtube_id) do nothing", [v.id, s <= 60 || /#shorts/i.test(v.snippet.title) ? "short" : "video", v.snippet.title, v.snippet.channelTitle, skillsIn(v.snippet.title, skills)]);
      }
    }
  }
  return { channels: channels.length, added };
}
