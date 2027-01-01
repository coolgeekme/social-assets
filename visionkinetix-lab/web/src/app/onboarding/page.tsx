import { redirect } from "next/navigation";
import { AthleteForm } from "@/components/athlete-form";
import { Logo } from "@/components/ui";
import { currentUser } from "@/lib/auth";

export const metadata = { title: "Add an athlete" };
export default async function Page() {
  const u = await currentUser();
  if (!u) redirect("/login");
  if (u.role !== "parent") redirect("/feed");
  return <main className="mx-auto max-w-xl px-5 py-8"><Logo /><h1 className="mb-6 mt-10 text-5xl">Who are we watching?</h1><AthleteForm /></main>;
}
