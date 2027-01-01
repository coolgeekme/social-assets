import Link from "next/link";
import { ResetForm } from "@/components/auth-forms";

export const metadata = { title: "Set a new password", robots: { index: false }, referrer: "no-referrer" as const };
export default async function Page({ searchParams }: { searchParams: Promise<{ token?: string | string[] }> }) {
  const { token } = await searchParams;
  return <><h1 className="mb-6 text-5xl">Set a new password</h1>{typeof token === "string" ? <ResetForm token={token} /> : <p className="text-dim">This link is incomplete. Ask for a new link and open it from the email. <Link className="font-bold text-ink underline" href="/forgot">Get a new link</Link></p>}</>;
}
