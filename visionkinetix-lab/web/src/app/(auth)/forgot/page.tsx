import Link from "next/link";
import { ForgotForm } from "@/components/auth-forms";
import { mailOn } from "@/lib/config";

export const dynamic = "force-dynamic";
export const metadata = { title: "Forgot password" };
export default function Page() {
  return <><h1 className="mb-2 text-5xl">Forgot password</h1>{mailOn() ? <><p className="mb-6 text-dim">We&apos;ll email you a link to set a new one.</p><ForgotForm /></> : <p className="text-dim">This site can&apos;t send email yet, so passwords can&apos;t be reset here.</p>}<p className="mt-6 text-sm text-dim">Remembered it? <Link className="font-bold text-ink underline" href="/login">Sign in</Link></p></>;
}
