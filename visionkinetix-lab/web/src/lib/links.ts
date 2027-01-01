/**
 * What a pasted link can actually do. Saving a link is not the same as having the video:
 * YouTube and Hudl don't let other apps pull the file, so those links need the original recording.
 */
export type LinkInfo = { provider: "youtube" | "hudl" | "dropbox" | "google_drive"; fetchable: boolean; url: string; videoId?: string; note: string };

const YT = new Set(["youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"]);

export function readLink(raw: string): LinkInfo | { error: string } {
  let u: URL;
  try { u = new URL(raw.trim()); } catch { return { error: "That doesn't look like a link. Paste the full address, starting with https://" }; }
  if (u.protocol !== "https:" || u.username || u.port) return { error: "Use a normal https:// link." };
  const h = u.hostname.toLowerCase();
  if (YT.has(h)) {
    const id = h === "youtu.be" ? u.pathname.slice(1).split("/")[0] : u.searchParams.get("v") ?? u.pathname.match(/^\/(?:shorts|live|embed)\/([^/]+)/)?.[1];
    if (!id || !/^[\w-]{11}$/.test(id)) return { error: "That YouTube link has no video in it." };
    return { provider: "youtube", fetchable: false, url: `https://www.youtube.com/watch?v=${id}`, videoId: id, note: "YouTube doesn't let apps download video, even your own. Add the original recording and we'll use this link to jump to each moment in the report." };
  }
  if (h === "hudl.com" || h.endsWith(".hudl.com")) return { provider: "hudl", fetchable: false, url: u.toString(), note: "Hudl has no way for outside apps to read video. If your team allows downloads, download the game from Hudl and add the file here." };
  if (h === "dropbox.com" || h === "www.dropbox.com") {
    if (!/^\/(s|scl\/fi)\//.test(u.pathname)) return { error: "Share a single video file from Dropbox, not a folder." };
    u.searchParams.set("dl", "1");
    return { provider: "dropbox", fetchable: true, url: u.toString(), note: "We'll copy the file from Dropbox, analyze it, then delete our copy." };
  }
  if (h === "drive.google.com") {
    const id = u.pathname.match(/^\/file\/d\/([\w-]{20,})/)?.[1] ?? u.searchParams.get("id");
    if (!id || !/^[\w-]{20,}$/.test(id)) return { error: "Share a single video file from Google Drive, not a folder." };
    const key = u.searchParams.get("resourcekey");
    return { provider: "google_drive", fetchable: true, url: `https://drive.usercontent.google.com/download?id=${id}&export=download&confirm=t${key && /^[\w-]+$/.test(key) ? `&resourcekey=${key}` : ""}`, note: "Set sharing to \"Anyone with the link\" first. We'll copy the file, analyze it, then delete our copy. Turn sharing off afterward." };
  }
  return { error: "We take links from YouTube, Hudl, Dropbox and Google Drive. For anything else, upload the file." };
}

export const PROVIDER: Record<string, string> = { youtube: "YouTube", hudl: "Hudl", dropbox: "Dropbox", google_drive: "Google Drive" };
