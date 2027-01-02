import type { Readable } from "node:stream";
import { local } from "./local";
import { s3 } from "./s3";

export type Part = { n: number; size_bytes: number; etag: string };
export type Upload = { storage_key: string; provider_upload_id: string | null; size_bytes: number; part_size: number };

/**
 * Where film lives while it is being analyzed.
 *  local: the browser sends parts to this server, which writes them to VK_DATA_DIR. Nothing leaves the machine. Default.
 *  s3:    the browser sends parts straight to a private bucket with short-lived signed URLs. Needed on Vercel
 *         (request bodies there stop at 4.5 MB). Off unless STORAGE=s3, because it puts film on a third party's servers.
 */
export type Storage = {
  name: "local" | "s3";
  partSize(size: number): number;
  /** `owed`: bytes other uploads have been promised but not sent yet. */
  begin(key: string, size: number, owed: number): Promise<string | null>;
  /** Local only: receive one part through this server. */
  put?(u: Upload, n: number, body: ReadableStream<Uint8Array>, expect: number): Promise<Part>;
  /** S3 only: URLs the browser uploads to directly. */
  sign?(u: Upload, ns: number[]): Promise<Record<number, string>>;
  /** S3 only: what the bucket says it has; the browser's word is not trusted. */
  list?(u: Upload): Promise<Part[]>;
  finish(u: Upload, parts: Part[]): Promise<void>;
  remove(prefix: string, u?: Upload | null): Promise<void>;
  read(key: string): Promise<Readable | null>;
};

export const storage = (): Storage => (process.env.STORAGE === "s3" ? s3() : local);
export const storageNamed = (n: string): Storage => (n === "s3" ? s3() : local);

export const partCount = (size: number, part: number) => Math.ceil(size / part);
export const partBytes = (size: number, part: number, n: number) => Math.min(part, size - (n - 1) * part);
