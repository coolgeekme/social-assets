import Link from "next/link";
import { SignupForm } from "@/components/auth-forms";
import { signupCode } from "@/lib/config";

export const dynamic = "force-dynamic";
export const metadata = { title: "Create account" };
export default function Page() {
  return <><h1 className="mb-2 text-5xl">Parent account</h1><p className="mb-6 text-dim">A parent or guardian sets this up and controls the film. Athletes join after with an invite code.</p><SignupForm needsCode={!!signupCode()} /><p className="mt-6 text-sm text-dim">Have a code? <Link className="font-bold text-ink underline" href="/join">Join as an athlete</Link>. Have an account? <Link className="font-bold text-ink underline" href="/login">Sign in</Link></p></>;
}
