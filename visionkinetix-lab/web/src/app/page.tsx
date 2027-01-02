import Link from "next/link";
import { redirect } from "next/navigation";
import { Logo } from "@/components/ui";
import { currentUser } from "@/lib/auth";
import { filmOpen } from "@/lib/config";

export const dynamic = "force-dynamic";

export default async function Landing() {
  if (await currentUser()) redirect("/feed");
  return (
    <main className="grid-bg flex min-h-dvh flex-col px-5 py-6 sm:px-10">
      <Logo />
      <div className="my-auto max-w-3xl py-14">
        <h1 className="text-[3.5rem] sm:text-8xl">Your game film picks <span className="text-red">your training.</span></h1>
        <p className="mt-6 max-w-xl text-lg text-dim">Send in a game. We find you on the floor, log what you did with timestamps, and build a feed of drills and videos around what needs work. When the film can&apos;t show something, we say so.</p>{!filmOpen() && <p className="mt-4 max-w-xl font-bold">Film opens soon. Training and drills are ready now.</p>}
        <div className="mt-8 flex flex-wrap gap-3"><Link className="btn-red" href="/signup">Create a parent account</Link><Link className="btn-line" href="/join">I have an invite code</Link><Link className="btn-text" href="/login">Sign in</Link></div>
      </div>
      <p className="max-w-xl text-sm text-dim">Basketball first. Film is deleted after it&apos;s analyzed. Only the report and training picks stay. <Link className="underline" href="/privacy">Privacy</Link></p>
    </main>
  );
}
