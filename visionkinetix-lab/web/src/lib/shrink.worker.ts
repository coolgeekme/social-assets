import { ALL_FORMATS, BlobSource, Conversion, getFirstEncodableVideoCodec, Input, Mp4OutputFormat, Output, StreamTarget, type StreamTargetChunk } from "mediabunny";
import { type Ask, CODECS, FPS, type Say, fit, longEnough } from "./shrink-plan";

/** Only exists in workers, so the page types don't include it. */
type Disk = { write(d: Uint8Array, o: { at: number }): number; truncate(n: number): void; flush(): void; close(): void };

/** Re-encodes one film at the size the analyzer reads, straight to private browser storage. Runs off the page so nothing freezes. */
const say = (m: Say) => postMessage(m);

onmessage = async (e: MessageEvent<Ask>) => {
  const { file, out: name, start, end } = e.data;
  try {
    const input = new Input({ source: new BlobSource(file), formats: ALL_FORMATS }), v = await input.getPrimaryVideoTrack();
    if (!v) return say({ kind: "no", why: "unreadable" });
    if (!(await v.canDecode())) return say({ kind: "no", why: "unsupported" });
    const length = await v.computeDuration(), to = Math.min(end ?? length, length), from = Math.min(start, to);
    if (!longEnough(from, to)) return say({ kind: "no", why: "range" });
    const size = fit(v.displayWidth, v.displayHeight);
    if (!start && end === null && file.size * 8 <= size.bitrate * length * 1.3) return say({ kind: "no", why: "small" });
    const codec = await getFirstEncodableVideoCodec([...CODECS], size); if (!codec) return say({ kind: "no", why: "unsupported" });
    const free = await navigator.storage.estimate().then((s) => (s.quota ?? Infinity) - (s.usage ?? 0)), need = (size.bitrate / 8) * (to - from);
    if (free < need * 1.3) return say({ kind: "no", why: "space" });

    const dir = await (await navigator.storage.getDirectory()).getDirectoryHandle("film", { create: true });
    const disk = await ((await dir.getFileHandle(name, { create: true })) as unknown as { createSyncAccessHandle(): Promise<Disk> }).createSyncAccessHandle();
    try {
      disk.truncate(0); let bytes = 0;
      const target = new StreamTarget(new WritableStream<StreamTargetChunk>({ write(c) { disk.write(c.data, { at: c.position }); bytes = Math.max(bytes, c.position + c.data.byteLength); } }), { chunked: true, chunkSize: 4 * 2 ** 20 });
      // No sound, and no tags: phones write where and when a video was filmed into them.
      const job = await Conversion.init({
        input, output: new Output({ format: new Mp4OutputFormat({ fastStart: false }), target }), trim: { start: from, end: to }, tracks: "primary", tags: {}, showWarnings: false, audio: { discard: true },
        video: { width: size.width, height: size.height, fit: "contain", frameRate: FPS, codec, bitrate: size.bitrate, keyFrameInterval: 2, allowTransformationMetadata: false },
      });
      if (!job.isValid) return say({ kind: "no", why: "unsupported" });
      let last = 0;
      job.onProgress = (p) => { if (p - last > 0.002 || p === 1) { last = p; say({ kind: "at", p, bytes }); } };
      await job.execute(); disk.flush(); say({ kind: "done", start: from, seconds: to - from });
    } finally { disk.close(); }
  } catch (x) { say({ kind: "no", why: "failed", detail: String(x).slice(0, 300) }); }
};
