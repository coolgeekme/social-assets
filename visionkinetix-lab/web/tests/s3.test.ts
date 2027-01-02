// The browser-to-bucket path against a local S3-compatible server (moto). Skipped when moto isn't installed.
import { type ChildProcess, spawn, spawnSync } from "node:child_process";
import { CreateBucketCommand, S3Client } from "@aws-sdk/client-s3";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import type { Storage, Upload } from "@/lib/storage";

const PY = process.env.VK_PYTHON ?? "python3", PORT = 5599, URL_ = `http://127.0.0.1:${PORT}`, MB = 2 ** 20;
const has = spawnSync(PY, ["-c", "import moto.server"]).status === 0;

describe.skipIf(!has)("s3 storage", () => {
  let srv: ChildProcess, s: Storage;
  beforeAll(async () => {
    srv = spawn(PY, ["-c", `from moto.server import main; main(['-p','${PORT}'])`], { stdio: "ignore" });
    for (let i = 0; i < 80; i++) { try { await fetch(URL_); break; } catch { await new Promise((r) => setTimeout(r, 250)); } }
    Object.assign(process.env, { S3_BUCKET: "vk-test", S3_REGION: "us-east-1", S3_ENDPOINT: URL_, S3_ACCESS_KEY_ID: "test", S3_SECRET_ACCESS_KEY: "test" });
    await new S3Client({ region: "us-east-1", endpoint: URL_, forcePathStyle: true, credentials: { accessKeyId: "test", secretAccessKey: "test" } }).send(new CreateBucketCommand({ Bucket: "vk-test" }));
    s = (await import("@/lib/storage/s3")).s3();
  }, 30_000);
  afterAll(() => { srv?.kill(); });

  it("uploads with signed URLs, knows what it has after a break, and deletes everything", async () => {
    const part = 5 * MB, data = Buffer.alloc(part * 2 + 1234, 7), u: Upload = { storage_key: "films/a/source", provider_upload_id: await s.begin("films/a/source", data.length, 0), size_bytes: data.length, part_size: part };
    const put = async (n: number) => { const r = await fetch((await s.sign!(u, [n]))[n], { method: "PUT", body: data.subarray((n - 1) * part, n * part) }); expect(r.ok).toBe(true); };
    await put(1); await put(3); expect((await s.list!(u)).map((p) => p.n)).toEqual([1, 3]); await put(2);
    await s.finish(u, await s.list!(u)); let got = 0; for await (const c of (await s.read("films/a/source"))!) got += (c as Buffer).length; expect(got).toBe(data.length);
    await s.remove("films/a"); expect(await s.read("films/a/source")).toBeNull();
  }, 30_000);
  it("refuses a file of the wrong size and cleans up an unfinished upload", async () => {
    const u: Upload = { storage_key: "films/b/source", provider_upload_id: await s.begin("films/b/source", 99, 0), size_bytes: 99, part_size: 5 * MB };
    await fetch((await s.sign!(u, [1]))[1], { method: "PUT", body: Buffer.alloc(50) }); await expect(s.finish(u, await s.list!(u))).rejects.toThrow(/wrong size/); await s.remove("films/b", u); expect(await s.read("films/b/source")).toBeNull();
  }, 30_000);
  it("keeps a 15 GB film under the 10,000-part limit", () => { for (const gb of [1, 15, 400]) expect((gb * 1e9) / s.partSize(gb * 1e9)).toBeLessThan(10_000); });
});
