import { createHash } from "node:crypto";
import { createReadStream } from "node:fs";
import { mkdir, open, rm, stat, statfs } from "node:fs/promises";
import path from "node:path";
import { isPublic } from "../config";
import { Fail } from "../http";
import type { Storage } from "./index";

export const dataDir = () => path.resolve(/*turbopackIgnore: true*/ process.env.VK_DATA_DIR ?? path.join(process.cwd(), "..", ".data"));

/** Keys are built by this server, but check anyway: nothing may resolve outside the data directory. */
export function resolveKey(key: string): string {
  const base = dataDir(), p = path.resolve(base, key);
  if (!p.startsWith(base + path.sep)) throw new Error("storage key escapes the data directory");
  return p;
}

const MB = 2 ** 20;

export const local: Storage = {
  name: "local",
  partSize: () => Number(process.env.VK_PART_MB ?? 16) * MB,
  async begin(key, size, owed) {
    const p = resolveKey(key);
    await mkdir(path.dirname(p), { recursive: true, mode: 0o700 });
    const s = await statfs(path.dirname(p)), free = Math.max(0, s.bavail * s.bsize - owed);                // files start empty, so the disk looks freer than it is
    if (free < size + 2048 * MB) throw new Fail(507, isPublic() ? "We don't have room for this film right now. Try again in a few hours." : `This computer has ${(free / 1e9).toFixed(0)} GB free. This film needs ${(size / 1e9 + 2).toFixed(0)} GB.`, "disk_full");
    const f = await open(p, "w", 0o600);
    await f.truncate(size);                       // sparse: parts can land in any order
    await f.close();
    return null;
  },
  async put(u, n, body, expect) {
    const f = await open(resolveKey(u.storage_key), "r+"), h = createHash("sha256");
    let pos = (n - 1) * u.part_size, got = 0;
    try {
      for await (const chunk of body as unknown as AsyncIterable<Uint8Array>) {
        got += chunk.byteLength;
        if (got > expect) throw new Fail(413, "Part is bigger than expected.", "part_size");
        h.update(chunk);
        for (let off = 0; off < chunk.byteLength;) {
          const { bytesWritten } = await f.write(chunk, off, chunk.byteLength - off, pos);
          off += bytesWritten; pos += bytesWritten;
        }
      }
    } finally { await f.close(); }
    if (got !== expect) throw new Fail(400, "Part was cut off. It will be sent again.", "part_short");
    return { n, size_bytes: got, etag: h.digest("hex") };
  },
  async finish(u) {
    const s = await stat(resolveKey(u.storage_key));
    if (s.size !== Number(u.size_bytes)) throw new Fail(409, "The uploaded file is the wrong size. Start again.", "size_mismatch");
  },
  async remove(prefix) { await rm(resolveKey(prefix), { recursive: true, force: true }); },
  async read(key) {
    const p = resolveKey(key);
    try { await stat(p); } catch { return null; }
    return createReadStream(p);
  },
};
