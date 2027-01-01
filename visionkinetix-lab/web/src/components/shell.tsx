import { Settings } from "lucide-react";
import Link from "next/link";
import { Logo } from "./ui";

/** Standard page frame. The feed doesn't use it because it fills the screen. */
export function Page({ children, wide }: { children: React.ReactNode; wide?: boolean }) {
  return (
    <main className={`mx-auto px-5 pb-12 pt-5 md:px-8 md:pt-10 ${wide ? "max-w-5xl" : "max-w-3xl"}`}>
      <div className="mb-8 flex items-center justify-between md:hidden"><Link href="/feed"><Logo className="text-lg" /></Link><Link href="/settings" aria-label="Settings" className="-mr-2 grid size-11 place-items-center text-dim"><Settings className="size-5" /></Link></div>
      {children}
    </main>
  );
}
