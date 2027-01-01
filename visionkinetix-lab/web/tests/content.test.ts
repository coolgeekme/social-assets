import { describe, expect, it } from "vitest";
import { type Db, refresh, skillsIn, verify } from "@/lib/content";
import { SPORTS } from "@/lib/sports";

const S = SPORTS.basketball.skills, json = (x: unknown, status = 200) => new Response(JSON.stringify(x), { status });
function fakeDb(ids: string[]) { const log: unknown[][] = []; const db: Db = { query: async (t, v) => { if (t.startsWith("select youtube_id")) return { rows: ids.map((youtube_id) => ({ youtube_id })) }; log.push([t.slice(0, 50), ...(v ?? [])]); return { rows: [] }; } }; return { db, log }; }

describe("skillsIn", () => {
  it.each([["3 Layup Finishes Over Shot Blockers", ["finishing"]], ["How To Guard Quick Players | On-Ball Defense", ["defense"]], ["My trip to the mall", []], ["Understanding the rules", []]])("%s", (t, want) => expect(skillsIn(t, S)).toEqual(want));
});

describe("verify", () => {
  it("hides blocked videos, keeps working ones and doesn't judge what it couldn't reach", async () => {
    const { db, log } = fakeDb(["good", "blocked", "offline", "busy"]);
    const r = await verify(db, async (u) => { const id = decodeURIComponent(u).split("v=")[1]; if (id === "offline") throw new Error("net"); return id === "good" ? json({ title: "T", author_name: "C" }) : json({}, id === "blocked" ? 401 : 503); });
    expect(r).toEqual({ ok: 1, blocked: 1, unreachable: 2 }); expect(log.map((l) => l[1])).toEqual(["good", "blocked"]);
  });
});

describe("refresh", () => {
  it("adds only embeddable, on-topic uploads from channels already in the catalogue", async () => {
    const { db, log } = fakeDb(["seed1"]), v = (id: string, title: string, over = {}) => ({ id, snippet: { title, channelId: "UC1", channelTitle: "Coach" }, status: { embeddable: true, privacyStatus: "public" }, contentDetails: { duration: "PT45S" }, ...over });
    const all: Record<string, unknown> = { seed1: v("seed1", "Layups"), new1: v("new1", "Quick closeout defense drill"), noembed: v("noembed", "Passing drill", { status: { embeddable: false, privacyStatus: "public" } }), long: v("long", "Dribbling full class", { contentDetails: { duration: "PT2H" } }) };
    const r = await refresh(db, "k", S, async (u) => {
      const x = new URL(u), p = x.pathname.split("/").pop();
      if (p === "videos") return json({ items: x.searchParams.get("id")!.split(",").map((i) => all[i]) });
      if (p === "channels") return json({ items: [{ contentDetails: { relatedPlaylists: { uploads: "UU1" } } }] });
      return json({ items: ["seed1", "new1", "noembed", "long", "vlog"].map((i) => ({ contentDetails: { videoId: i }, snippet: { title: i === "vlog" ? "A day with me" : (all[i] as { snippet: { title: string } }).snippet.title } })) });
    });
    expect(r).toEqual({ channels: 1, added: 1 }); expect(log).toHaveLength(1); expect(log[0].slice(1)).toEqual(["new1", "short", "Quick closeout defense drill", "Coach", ["defense"]]);
  });
});
