import Link from "next/link";
import { JoinForm } from "@/components/auth-forms";

export const metadata = { title: "Join" };
export default function Page() {
  return <><h1 className="mb-2 text-5xl">Join your team of two</h1><p className="mb-6 text-dim">Ask your parent for a code. They'll find it in Settings.</p><JoinForm /><p className="mt-6 text-sm text-dim">Already joined? <Link className="font-bold text-ink underline" href="/login">Sign in</Link></p></>;
}
