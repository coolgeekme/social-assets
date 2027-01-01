import { Nav } from "@/components/nav";
import { need } from "@/lib/auth";

export const dynamic = "force-dynamic";

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const { athlete } = await need();
  return <><Nav athlete={athlete.name} number={athlete.jersey_number} /><div className="pb-[calc(3.5rem+env(safe-area-inset-bottom))] md:pb-0 md:pl-56">{children}</div></>;
}
