import { readdir, realpath, stat } from "node:fs/promises";
import path from "node:path";
import { isPublic } from "./config";
import { Fail } from "./http";

const EXT = new Set([".mp4", ".mov", ".m4v", ".mkv", ".avi", ".mts", ".ts", ".webm"]);
/** A folder on this computer whose films can be analyzed in place, so a 15 GB half never gets copied. Never on a public site: every parent would see it. */
export const inboxDir = () => (process.env.VK_INBOX_DIR && process.env.STORAGE !== "s3" && !isPublic() ? path.resolve(/*turbopackIgnore: true*/ process.env.VK_INBOX_DIR) : null);

export async function inboxFiles(): Promise<{ name: string; size: number }[]> {
  const d = inboxDir();
  if (!d) return [];
  const names = await readdir(d).catch(() => [] as string[]), out = [];
  for (const name of names) {
    if (!EXT.has(path.extname(name).toLowerCase())) continue;
    const s = await stat(path.join(d, name)).catch(() => null);
    if (s?.isFile()) out.push({ name, size: s.size, at: s.mtimeMs });
  }
  return out.sort((a, b) => b.at - a.at).map(({ name, size }) => ({ name, size }));
}

export async function inboxPath(name: string): Promise<{ path: string; size: number }> {
  const d = inboxDir();
  if (!d) throw new Fail(400, "The film inbox is off. Set VK_INBOX_DIR.");
  const root = await realpath(d), p = await realpath(path.join(root, path.basename(name))).catch(() => null);
  if (!p || path.dirname(p) !== root || !EXT.has(path.extname(p).toLowerCase())) throw new Fail(404, "That file isn't in the film inbox anymore.");
  return { path: p, size: (await stat(p)).size };
}
