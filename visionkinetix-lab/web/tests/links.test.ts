import { describe, expect, it } from "vitest";
import { readLink } from "@/lib/links";

const ok = (u: string) => { const r = readLink(u); if ("error" in r) throw new Error(r.error); return r; };

describe("readLink", () => {
  it.each(["https://www.youtube.com/watch?v=Q9rqFgaMgBM&t=3", "https://youtu.be/Q9rqFgaMgBM?si=x", "https://www.youtube.com/shorts/Q9rqFgaMgBM", "https://m.youtube.com/live/Q9rqFgaMgBM"])("knows YouTube can't be analyzed from a link: %s", (u) => expect(ok(u)).toMatchObject({ provider: "youtube", fetchable: false, videoId: "Q9rqFgaMgBM" }));
  it("doesn't pretend Hudl works", () => expect(ok("https://www.hudl.com/video/3/1/abc")).toMatchObject({ provider: "hudl", fetchable: false }));
  it("turns a Dropbox share into a direct download", () => expect(ok("https://www.dropbox.com/scl/fi/abc/game.mp4?rlkey=k&dl=0")).toMatchObject({ fetchable: true, url: "https://www.dropbox.com/scl/fi/abc/game.mp4?rlkey=k&dl=1" }));
  it("turns a Drive share into a direct download", () => expect(ok("https://drive.google.com/file/d/1AbCdEfGhIjKlMnOpQrStUvWxYz012345/view?usp=sharing").url).toBe("https://drive.usercontent.google.com/download?id=1AbCdEfGhIjKlMnOpQrStUvWxYz012345&export=download&confirm=t"));
  it.each(["http://www.dropbox.com/s/a/b.mp4", "https://evil.com/x.mp4", "https://dropbox.com.evil.com/s/a", "https://169.254.169.254/", "https://user@www.dropbox.com/s/a/b", "https://www.dropbox.com:8443/s/a/b", "file:///etc/passwd", "nope", "https://drive.google.com/drive/folders/1AbCdEfGhIjKlMnOpQrStUvWxYz012345", "https://www.youtube.com/@channel"])("refuses %s", (u) => expect(readLink(u)).toHaveProperty("error"));
});
