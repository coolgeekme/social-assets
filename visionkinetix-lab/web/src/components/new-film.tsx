"use client";
import { useState } from "react";
import { api } from "@/lib/client";
import { bytes } from "@/lib/format";
import { readLink } from "@/lib/links";
import { COLORS } from "@/lib/sports";
import { Field, Problem, useSubmit } from "./form";
import type { Range } from "@/lib/shrink-plan";
import { Trim } from "./trim";
import { handoff } from "./uploader";

const cap = (s: string) => s[0].toUpperCase() + s.slice(1);
type Src = "upload" | "link" | "inbox";

export function NewFilm({ inbox, files }: { inbox: boolean; files: { name: string; size: number }[] }) {
  const [src, setSrc] = useState<Src>("upload"), [url, setUrl] = useState(""), [file, setFile] = useState<File | null>(null), [range, setRange] = useState<Range | null>({ start: 0, end: null });
  const link = url.trim() ? readLink(url) : null;
  const { busy, error, onSubmit } = useSubmit(async (f) => {
    const v = (k: string) => String(f.get(k) ?? "") || null;
    const r = await api<{ id: string }>("/api/films", "POST", { title: v("title") ?? "", played_on: v("played_on"), segment: v("segment"), source: src, url, inbox_file: v("inbox_file") ?? undefined, team_color: v("team_color"), opponent_color: v("opponent_color"), rights: f.get("rights") === "on" });
    if (src === "upload" && file && range) handoff.set(r.id, { file, range });
    return `/film/${r.id}`;
  });
  const tab = (s: Src, l: string) => <button type="button" role="radio" aria-checked={src === s} onClick={() => setSrc(s)} className={`min-h-11 flex-1 rounded-sm px-3 text-sm font-bold ${src === s ? "bg-ink text-bg" : "text-dim hover:text-ink"}`}>{l}</button>;
  return (
    <form onSubmit={onSubmit} className="space-y-6">
      <div role="radiogroup" aria-label="Where is the film?" className="flex gap-1 rounded-sm border border-line2 p-1">{tab("upload", "Upload")}{tab("link", "Link")}{inbox && tab("inbox", "Folder")}</div>
      {src === "upload" && (
        <div><Field label="Recording" hint="Any size. We make a small copy on this device and only send that."><input type="file" accept="video/*,.mkv,.mts,.ts" required onChange={(e) => { setFile(e.target.files?.[0] ?? null); setRange({ start: 0, end: null }); }} className="field py-2 file:mr-3 file:rounded-sm file:border-0 file:bg-raise file:px-3 file:py-1 file:font-bold file:text-ink" /></Field>{file && <Trim key={`${file.name}${file.size}`} file={file} onChange={setRange} />}</div>
      )}
      {src === "link" && (
        <div>
          <Field label="Link to the film" hint="YouTube, Hudl, Dropbox or Google Drive."><input className="field" type="url" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://" required /></Field>
          {link && <p data-testid="link-note" className={`mt-3 rounded-sm border px-3 py-2 text-sm ${"error" in link ? "border-red" : link.fetchable ? "border-green" : "border-amber"}`}>{"error" in link ? link.error : <><b>{link.fetchable ? "We can use this link. " : "This link alone isn't enough. "}</b>{link.note}</>}</p>}
        </div>
      )}
      {src === "inbox" && (files.length
        ? <Field label="File in your film folder" hint="Analyzed in place. No copy is made and your original is never deleted."><select className="field" name="inbox_file" required>{files.map((f) => <option key={f.name} value={f.name}>{f.name} ({bytes(f.size)})</option>)}</select></Field>
        : <p className="rounded-sm border border-line2 p-4 text-sm text-dim">Your film folder is empty. Move a recording into it, then reload this page.</p>)}
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Name this film"><input className="field" name="title" maxLength={80} placeholder="vs Central" required /></Field>
        <Field label="Game date"><input className="field" name="played_on" type="date" /></Field>
        <Field label="Your team's jersey color"><select className="field" name="team_color" defaultValue="" required><option value="" disabled>Pick a color</option>{COLORS.map((c) => <option key={c} value={c}>{cap(c)}</option>)}</select></Field>
        <Field label="Other team's color"><select className="field" name="opponent_color" defaultValue=""><option value="">Not sure</option>{COLORS.map((c) => <option key={c} value={c}>{cap(c)}</option>)}</select></Field>
        <Field label="What's on it?"><select className="field" name="segment" defaultValue="full"><option value="full">Full game</option><option value="first_half">First half</option><option value="second_half">Second half</option><option value="clip">A clip</option></select></Field>
      </div>
      <label className="flex gap-3 rounded-sm border border-line2 p-4 text-sm"><input type="checkbox" name="rights" required className="mt-0.5 size-5 shrink-0 accent-red" /><span><b>I recorded this or have permission to use it.</b> Our copy and every frame are deleted once the report is done.</span></label>
      <Problem>{error}</Problem>
      <button className="btn-red w-full sm:w-auto" disabled={busy || (src === "upload" && !range) || (link && "error" in link && src === "link") || (src === "inbox" && !files.length)}>{busy ? "Starting" : src === "link" && link && !("error" in link) && !link.fetchable ? "Save link, then add file" : "Start analysis"}</button>
    </form>
  );
}
