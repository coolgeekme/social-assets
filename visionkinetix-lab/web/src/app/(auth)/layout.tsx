import Link from "next/link";
import { Logo } from "@/components/ui";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <main className="grid-bg flex min-h-dvh flex-col items-center px-5 py-8 sm:justify-center">
      <div className="w-full max-w-sm"><Link href="/" className="mb-10 inline-block"><Logo /></Link>{children}<p className="mt-10 text-sm text-dim"><Link className="underline" href="/privacy">Privacy</Link></p></div>
    </main>
  );
}
