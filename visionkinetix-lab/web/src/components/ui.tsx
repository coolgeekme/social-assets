import { ArrowDown, ArrowUp, CircleDashed, Minus } from "lucide-react";
import type { Level } from "@/lib/assess";

export const LEVEL: Record<Level, { label: string; tone: string; Icon: typeof ArrowUp }> = {
  strength: { label: "Strength", tone: "text-green", Icon: ArrowUp },
  developing: { label: "On track", tone: "text-ink", Icon: Minus },
  priority: { label: "Work on this", tone: "text-amber", Icon: ArrowDown },
  insufficient: { label: "Not enough film", tone: "text-faint", Icon: CircleDashed },
};

export function LevelTag({ level, className = "" }: { level: Level; className?: string }) {
  const { label, tone, Icon } = LEVEL[level];
  return <span className={`inline-flex items-center gap-1 whitespace-nowrap text-sm font-bold ${tone} ${className}`}><Icon aria-hidden className="size-4" strokeWidth={2.5} />{label}</span>;
}

export function Logo({ className = "" }: { className?: string }) {
  return (
    <span className={`inline-flex items-center gap-2 font-head text-xl font-extrabold uppercase tracking-tight ${className}`}>
      <svg viewBox="0 0 32 32" className="size-7" aria-hidden><rect width="32" height="32" rx="3" fill="#FF3B30" /><path d="M6 9l6 14 4-9m0 0 4 9 6-14M16 14V9" fill="none" stroke="#0A0A0A" strokeWidth="3" strokeLinejoin="round" /></svg>
      VisionKinetix<span className="-ml-1 text-red">Lab</span>
    </span>
  );
}

export function PageHead({ title, children, action }: { title: string; children?: React.ReactNode; action?: React.ReactNode }) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
      <div className="min-w-0"><h1 className="text-[2.5rem] sm:text-5xl">{title}</h1>{children && <p className="mt-2 max-w-prose text-dim">{children}</p>}</div>
      {action}
    </header>
  );
}

export function DemoTag({ text = "Demo: synthetic game" }: { text?: string }) {
  return <span className="inline-block rounded-sm border border-dashed border-amber px-1.5 py-0.5 text-xs font-bold text-amber">{text}</span>;
}

export function Empty({ title, children, action }: { title: string; children: React.ReactNode; action?: React.ReactNode }) {
  return <div className="card grid-bg px-6 py-14 text-center"><h2 className="text-3xl">{title}</h2><p className="mx-auto mt-3 max-w-md text-dim">{children}</p>{action && <div className="mt-6">{action}</div>}</div>;
}
