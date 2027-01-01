import Link from "next/link";
import { LoginForm } from "@/components/auth-forms";
import { mailOn } from "@/lib/config";

export const dynamic = "force-dynamic";       // the links depend on this server's settings
export const metadata = { title: "Sign in" };
export default function Page() {
  return <><h1 className="mb-6 text-5xl">Sign in</h1><LoginForm />{mailOn() && <p className="mt-6 text-sm"><Link className="font-bold underline" href="/forgot">Forgot your password?</Link></p>}<p className="mt-6 text-sm text-dim">New here? <Link className="font-bold text-ink underline" href="/signup">Create a parent account</Link></p></>;
}
