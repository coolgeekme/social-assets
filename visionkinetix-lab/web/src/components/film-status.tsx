import type { Film } from "@/lib/queries";

const S: Record<string, [string, string]> = {
  awaiting_file: ["Needs the file", "text-amber"], uploading: ["Upload not finished", "text-amber"], queued: ["In line", "text-dim"], processing: ["Analyzing", "text-ink"],
  needs_confirmation: ["Needs you", "text-amber"], ready: ["Report ready", "text-green"], failed: ["Didn't work", "text-red2"], canceled: ["Canceled", "text-dim"],
};
export function FilmStatus({ f }: { f: Pick<Film, "status" | "progress"> }) {
  const [l, c] = S[f.status] ?? [f.status, "text-dim"];
  return <span className={`whitespace-nowrap text-sm font-bold ${c}`}>{l}{f.status === "processing" && <span className="num"> {Math.floor((f.progress ?? 0) * 100)}%</span>}</span>;
}
