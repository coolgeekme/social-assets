"use client";
import { ChartNoAxesColumn, Clapperboard, Dumbbell, LayoutDashboard, Play, Settings } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Logo } from "./ui";

const TABS = [["/feed", "Feed", Play], ["/film", "Film", Clapperboard], ["/skills", "Skills", ChartNoAxesColumn], ["/drills", "Drills", Dumbbell], ["/home", "Progress", LayoutDashboard]] as const;

export function Nav({ athlete, number }: { athlete: string; number: string | null }) {
  const at = usePathname(), on = (h: string) => at === h || at.startsWith(h + "/");
  return (
    <>
      <nav aria-label="Main" className="fixed inset-x-0 bottom-0 z-20 grid grid-cols-5 border-t border-line bg-bg pb-[env(safe-area-inset-bottom)] md:hidden">
        {TABS.map(([h, l, I]) => <Link key={h} href={h} aria-current={on(h) ? "page" : undefined} className={`flex h-14 flex-col items-center justify-center gap-0.5 text-[11px] font-bold ${on(h) ? "text-ink" : "text-faint"}`}><I aria-hidden className={`size-5 ${on(h) ? "text-red" : ""}`} />{l}</Link>)}
      </nav>
      <nav aria-label="Main" className="fixed inset-y-0 left-0 hidden w-56 flex-col border-r border-line px-3 py-5 md:flex">
        <Link href="/feed" className="mb-8 px-2"><Logo className="text-lg" /></Link>
        {TABS.map(([h, l, I]) => <Link key={h} href={h} aria-current={on(h) ? "page" : undefined} className={`flex h-11 items-center gap-3 rounded-sm px-3 text-sm font-bold ${on(h) ? "bg-raise text-ink" : "text-dim hover:text-ink"}`}><I aria-hidden className={`size-5 ${on(h) ? "text-red" : ""}`} />{l}</Link>)}
        <Link href="/settings" aria-current={on("/settings") ? "page" : undefined} className={`mt-auto flex h-12 items-center gap-3 rounded-sm px-3 text-sm font-bold ${on("/settings") ? "bg-raise" : "text-dim hover:text-ink"}`}><span className="num grid size-7 place-items-center rounded-sm border border-line2 text-xs text-ink">{number ?? athlete[0]}</span><span className="truncate">{athlete}</span><Settings aria-hidden className="ml-auto size-4" /></Link>
      </nav>
    </>
  );
}
