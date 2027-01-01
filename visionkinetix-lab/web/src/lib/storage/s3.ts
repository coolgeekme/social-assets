import type { Readable } from "node:stream";
import { AbortMultipartUploadCommand, CompleteMultipartUploadCommand, CreateMultipartUploadCommand, DeleteObjectsCommand, GetObjectCommand, HeadObjectCommand, ListObjectsV2Command, ListPartsCommand, S3Client, UploadPartCommand } from "@aws-sdk/client-s3";
import { getSignedUrl } from "@aws-sdk/s3-request-presigner";
import { Fail } from "../http";
import { type Part, type Storage, partBytes } from "./index";

const MB = 2 ** 20;
let cached: Storage | null = null;

/** Any S3-compatible private bucket (AWS S3, Cloudflare R2, MinIO). */
export function s3(): Storage {
  if (cached) return cached;
  const Bucket = process.env.S3_BUCKET;
  if (!Bucket) throw new Error("STORAGE=s3 needs S3_BUCKET, S3_REGION and credentials.");
  const c = new S3Client({
    region: process.env.S3_REGION ?? "auto", endpoint: process.env.S3_ENDPOINT, forcePathStyle: !!process.env.S3_ENDPOINT,
    requestChecksumCalculation: "WHEN_REQUIRED", responseChecksumValidation: "WHEN_REQUIRED",
    ...(process.env.S3_ACCESS_KEY_ID ? { credentials: { accessKeyId: process.env.S3_ACCESS_KEY_ID, secretAccessKey: process.env.S3_SECRET_ACCESS_KEY ?? "" } } : {}),
  });
  const list = async (Key: string, UploadId: string): Promise<Part[]> => {
    const out: Part[] = [];
    let marker: string | undefined;
    do {
      const r = await c.send(new ListPartsCommand({ Bucket, Key, UploadId, PartNumberMarker: marker }));
      for (const p of r.Parts ?? []) out.push({ n: p.PartNumber!, size_bytes: p.Size!, etag: p.ETag! });
      marker = r.IsTruncated ? r.NextPartNumberMarker : undefined;
    } while (marker);
    return out;
  };
  return (cached = {
    name: "s3",
    partSize: (size) => Math.max(32 * MB, Math.ceil(size / 9000 / MB) * MB),          // S3 allows 10,000 parts
    async begin(Key) { return (await c.send(new CreateMultipartUploadCommand({ Bucket, Key, ContentType: "application/octet-stream" }))).UploadId ?? null; },
    async sign(u, ns) {                                                          // the length is signed too, so a link only takes the part it was made for
      const urls = await Promise.all(ns.map((n) => getSignedUrl(c, new UploadPartCommand({ Bucket, Key: u.storage_key, UploadId: u.provider_upload_id!, PartNumber: n, ContentLength: partBytes(u.size_bytes, u.part_size, n) }), { expiresIn: 3600 })));
      return Object.fromEntries(ns.map((n, i) => [n, urls[i]]));
    },
    list: (u) => list(u.storage_key, u.provider_upload_id!),
    async finish(u, parts) {
      await c.send(new CompleteMultipartUploadCommand({ Bucket, Key: u.storage_key, UploadId: u.provider_upload_id!, MultipartUpload: { Parts: parts.sort((a, b) => a.n - b.n).map((p) => ({ PartNumber: p.n, ETag: p.etag })) } }));
      const h = await c.send(new HeadObjectCommand({ Bucket, Key: u.storage_key }));
      if (h.ContentLength !== Number(u.size_bytes)) throw new Fail(409, "The uploaded file is the wrong size. Start again.", "size_mismatch");
    },
    async remove(prefix, u) {
      if (u?.provider_upload_id) await c.send(new AbortMultipartUploadCommand({ Bucket, Key: u.storage_key, UploadId: u.provider_upload_id })).catch(() => undefined);
      for (;;) {
        const r = await c.send(new ListObjectsV2Command({ Bucket, Prefix: `${prefix}/` }));
        if (!r.Contents?.length) return;
        await c.send(new DeleteObjectsCommand({ Bucket, Delete: { Objects: r.Contents.map((o) => ({ Key: o.Key! })) } }));
      }
    },
    async read(Key) {
      try { return (await c.send(new GetObjectCommand({ Bucket, Key }))).Body as Readable; } catch { return null; }
    },
  } satisfies Storage);
}
