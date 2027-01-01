"use client";
import { Bookmark, Check, ExternalLink, EyeOff, Play } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import type { FeedItem } from "@/lib/feed";
import { api } from "@/lib/client";
import { clock } from "@/lib/format";
import { LevelTag } from "./ui";

const send = (key: string, action: string) => api("/api/feed/events", "POST", { key, action }).catch(() => undefined);

export function Feed({ items: initial, demo }: { items: FeedItem[]; demo: boolean }) {
  const [items, setItems] = useState(initial), [active, setActive] = useState(0), box = useRef<HTMLDivElement>(null), seen = useRef(new Set<string>());

  useEffect(() => {
    const io = new IntersectionObserver((es) => { for (const e of es) if (e.isIntersecting) setActive(Number((e.target as HTMLElement).dataset.i)); }, { root: box.current, threshold: 0.6 });
    box.current?.querySelectorAll("[data-i]").forEach((n) => io.observe(n));
    return () => io.disconnect();
  }, [items]);

  useEffect(() => {        // a card counts as seen after three seconds, so a fast swipe doesn't bury it
    const it = items[active];
    if (!it || seen.current.has(it.key)) return;
    const t = setTimeout(() => { seen.current.add(it.key); void send(it.key, "view"); }, 3000);
    return () => clearTimeout(t);
  }, [active, items]);

  const go = useCallback((d: number) => box.current?.children[Math.max(0, Math.min(items.length - 1, active + d))]?.scrollIntoView({ behavior: "smooth" }), [active, items.length]);
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if ((e.target as HTMLElement).closest("input,select,textarea")) return; if (e.key === "ArrowDown" || e.key === "j") { e.preventDefault(); go(1); } if (e.key === "ArrowUp" || e.key === "k") { e.preventDefault(); go(-1); } };
    addEventListener("keydown", k); return () => removeEventListener("keydown", k);
  }, [go]);

  return (
    <div ref={box} tabIndex={0} aria-label="Training feed" className="no-bar h-[calc(100dvh-3.5rem-env(safe-area-inset-bottom))] snap-y snap-mandatory overflow-y-auto overscroll-contain outline-none md:h-dvh">
      {items.map((it, i) => (
        <Card key={it.key} it={it} i={i} n={items.length} on={i === active} near={Math.abs(i - active) <= 2} demo={demo}
          onHide={() => { void send(it.key, "hide"); setItems((x) => x.filter((y) => y.key !== it.key)); }}
          onSave={() => { void send(it.key, it.saved ? "unsave" : "save"); setItems((x) => x.map((y) => (y.key === it.key ? { ...y, saved: !y.saved } : y))); }} />
      ))}
    </div>
  );
}

function Card({ it, i, n, on, near, demo, onHide, onSave }: { it: FeedItem; i: number; n: number; on: boolean; near: boolean; demo: boolean; onHide: () => void; onSave: () => void }) {
  const title = it.video?.title ?? it.drill!.title;
  return (
    <article data-i={i} aria-label={title} aria-posinset={i + 1} aria-setsize={n} className="flex h-full snap-start snap-always flex-col overflow-hidden border-b border-line md:flex-row md:items-center md:justify-center md:gap-10 md:px-10">
      <div className="relative min-h-0 flex-1 md:flex md:h-full md:flex-none md:items-center md:py-8">{it.video ? <Player it={it} on={on} near={near} /> : <DrillFace it={it} />}</div>
      <div className="shrink-0 border-t border-line bg-card px-5 pb-4 pt-4 md:w-96 md:border-0 md:bg-transparent md:p-0">
        <div className="flex items-center justify-between gap-3"><span className="font-head text-xl font-extrabold uppercase tracking-tight text-red">{it.skillLabel}</span><LevelTag level={it.level} /></div>
        {it.video && <h2 className="mt-1 line-clamp-2 font-sans text-base font-bold normal-case leading-snug tracking-normal">{title}</h2>}
        {it.video?.channel && <p className="text-sm text-dim">{it.video.channel}</p>}
        <p className="mt-2 text-sm"><b>Why this:</b> {it.reason}{demo && <span className="text-amber"> (demo film)</span>}</p>
        {it.evidence.length > 0 && (
          <ul className="no-bar -mx-5 mt-2 flex gap-2 overflow-x-auto px-5 md:mx-0 md:flex-col md:px-0">
            {it.evidence.map((e) => <li key={e.film_id + e.t0} className="shrink-0"><Link href={`/film/${e.film_id}?t=${e.t0.toFixed(1)}`} className="flex min-h-9 items-center gap-2 rounded-sm border border-line2 px-2.5 text-sm hover:bg-raise"><span className="num font-bold">{clock(e.t0)}</span><span className="max-w-56 truncate text-dim">{e.note}</span></Link></li>)}
          </ul>
        )}
        <div className="mt-3 flex gap-2">
          {it.drill ? <Link href={`/drills#${it.drill.id}`} className="btn-red flex-1"><Check aria-hidden className="size-4" />Do this drill</Link>
            : <a href={`https://www.youtube.com/${it.kind === "short" ? "shorts/" : "watch?v="}${it.video!.youtube_id}`} target="_blank" rel="noreferrer" className="btn-line flex-1"><ExternalLink aria-hidden className="size-4" />Open on YouTube</a>}
          <button onClick={onSave} aria-pressed={it.saved} aria-label={it.saved ? "Remove from saved" : "Save"} className="btn-line w-12 px-0"><Bookmark className={`size-5 ${it.saved ? "fill-green text-green" : ""}`} /></button>
          <button onClick={onHide} aria-label="Not for me" title="Not for me" className="btn-line w-12 px-0"><EyeOff className="size-5" /></button>
        </div>
      </div>
    </article>
  );
}

/** YouTube's own player, only mounted for the card on screen. Nothing is drawn over it, as their terms require. */
function Player({ it, on, near }: { it: FeedItem; on: boolean; near: boolean }) {
  const v = it.video!, tall = it.kind === "short", [play, setPlay] = useState(false), [noThumb, setNoThumb] = useState(false);
  useEffect(() => {
    if (!on) { setPlay(false); return; }
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const t = setTimeout(() => setPlay(true), 600);
    return () => clearTimeout(t);
  }, [on]);
  const shape = tall ? "mx-auto h-full aspect-[9/16] max-w-full md:max-h-[820px]" : "absolute inset-x-0 top-1/2 aspect-video -translate-y-1/2 md:static md:w-[min(46vw,760px)] md:translate-y-0";
  return (
    <div className={`${shape} overflow-hidden bg-black md:rounded-sm md:border md:border-line`}>
      {play ? (
        <iframe className="size-full" title={v.title} allow="autoplay; encrypted-media; picture-in-picture; fullscreen" referrerPolicy="strict-origin-when-cross-origin"
          src={`https://www.youtube-nocookie.com/embed/${v.youtube_id}?autoplay=1&mute=1&playsinline=1&rel=0${tall ? `&loop=1&playlist=${v.youtube_id}` : ""}`} />
      ) : (
        <button onClick={() => setPlay(true)} aria-label={`Play ${v.title}`} className="relative grid size-full place-items-center">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          {near && !noThumb && <img src={`https://i.ytimg.com/vi/${v.youtube_id}/hqdefault.jpg`} alt="" ref={(i) => { if (i?.complete && !i.naturalWidth) setNoThumb(true); }} onError={() => setNoThumb(true)} className="absolute inset-0 size-full object-cover opacity-60" />}
          <span className="relative grid size-16 place-items-center rounded-full bg-ink text-bg"><Play aria-hidden className="ml-1 size-7 fill-bg" /></span>
        </button>
      )}
    </div>
  );
}

function DrillFace({ it }: { it: FeedItem }) {
  const d = it.drill!;
  return (
    <div className="grid-bg no-bar flex h-full flex-col justify-center overflow-y-auto px-6 py-6 md:h-auto md:max-h-full md:w-[440px] md:rounded-sm md:border md:border-line md:bg-card md:p-10">
      <h2 className="text-[2.75rem] md:text-5xl">{d.title}</h2>
      <p className="mt-3 text-dim">{d.why}</p>
      <ol className="mt-5 space-y-3">{d.steps.map((s, i) => <li key={s} className="flex gap-3"><span className="num w-5 shrink-0 font-bold text-red">{i + 1}</span><span>{s}</span></li>)}</ol>
      <p className="mt-5 text-sm text-dim">{d.minutes} min, {d.per_week} times a week. {d.equipment}.</p>
    </div>
  );
}
