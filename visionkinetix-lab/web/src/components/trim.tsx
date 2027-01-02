"use client";
import { useEffect, useRef, useState } from "react";
import { clock } from "@/lib/format";
import { type Range, longEnough, seconds } from "@/lib/shrink-plan";

/** Cuts the ends off before anything is sent. The preview plays from this device. */
export function Trim({ file, onChange }: { file: File; onChange: (r: Range | null) => void }) {
  const [a, setA] = useState(""), [b, setB] = useState(""), [url, setUrl] = useState<string | null>(null), [open, setOpen] = useState(false), vid = useRef<HTMLVideoElement>(null);
  useEffect(() => { if (!open) return; const u = URL.createObjectURL(file); setUrl(u); return () => URL.revokeObjectURL(u); }, [file, open]);
  const s = seconds(a), e = seconds(b), bad = s === undefined || e === undefined || (e !== null && !longEnough(s ?? 0, e));
  useEffect(() => { onChange(bad ? null : { start: s ?? 0, end: e ?? null }); }, [a, b]);      // eslint-disable-line react-hooks/exhaustive-deps
  const here = (set: (v: string) => void) => set(clock(vid.current?.currentTime ?? 0));
  const box = (label: string, v: string, set: (v: string) => void, hint: string) => (
    <div className="min-w-0 flex-1"><label className="block text-sm font-bold">{label}<input className="field num mt-1.5" inputMode="numeric" value={v} onChange={(x) => set(x.target.value)} placeholder={hint} /></label>{url && <button type="button" className="mt-1 min-h-11 text-sm font-bold underline" onClick={() => here(set)}>Use this moment</button>}</div>
  );
  return (
    <details className="mt-3 rounded-sm border border-line2 px-4" onToggle={(x) => setOpen(x.currentTarget.open)}>
      <summary className="flex min-h-11 items-center text-sm font-bold">Cut warmups or extra time off the ends</summary>
      <div className="space-y-3 pb-4">
        <p className="text-sm text-dim">A shorter film finishes sooner. Keep every minute they play, because more plays make a better training feed.</p>
        {url && <video ref={vid} src={url} controls muted playsInline preload="metadata" className="max-h-64 w-full bg-black" onError={() => setUrl(null)} />}
        <div className="flex gap-3">{box("Start at", a, setA, "0:00")}{box("Stop at", b, setB, "End")}</div>
        {bad && <p role="alert" className="text-sm text-red">Use times like 12:30, with at least 5 seconds between them.</p>}
      </div>
    </details>
  );
}
