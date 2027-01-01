import Link from "next/link";
import { VerifyForm } from "@/components/auth-forms";

export const metadata = { title: "Confirm your email", robots: { index: false }, referrer: "no-referrer" as const };
export default async function Page({ searchParams }: { searchParams: Promise<{ token?: string | string[] }> }) {
  const { token } = await searchParams;
  return <><h1 className="mb-6 text-5xl">Confirm your email</h1>{typeof token === "string" ? <VerifyForm token={token} /> : <p className="text-dim">This link is incomplete. Sign in and ask for a new link. <Link className="font-bold text-ink underline" href="/login">Sign in</Link></p>}</>;
}
