import { ChevronRight, Plus } from "lucide-react";
import Link from "next/link";
import { FilmStatus } from "@/components/film-status";
import { Page } from "@/components/shell";
import { DemoTag, Empty, PageHead } from "@/components/ui";
import { need } from "@/lib/auth";
import { SEGMENT, date } from "@/lib/format";
import { films } from "@/lib/queries";

export const metadata = { title: "Film" };
export default async function FilmPage() {
  const { user, athlete } = await need(), F = await films(athlete.id), add = user.role === "parent" && <Link href="/film/new" className="btn-red"><Plus aria-hidden className="size-4" />Add film</Link>;
  return (
    <Page>
      <PageHead title="Film" action={F.length > 0 && add} />
      {!F.length ? <Empty title="No film yet" action={add}>{user.role === "parent" ? "Add a game and the report shows what the camera saw, with times you can check." : "Your parent adds game film from their account. Reports show up here."}</Empty> : (
        <ul className="divide-y divide-line border-y border-line">
          {F.map((f) => (
            <li key={f.id}><Link href={`/film/${f.id}`} className="flex min-h-18 items-center gap-4 py-3 hover:bg-card">
              <span className="min-w-0 flex-1"><span className="block truncate text-base font-bold">{f.title}</span><span className="text-sm text-dim">{date(f.played_on ?? String(new Date(f.created_at).toISOString()))}, {SEGMENT[f.segment].toLowerCase()}</span> {f.is_demo && <DemoTag />}</span>
              <FilmStatus f={f} /><ChevronRight aria-hidden className="size-5 shrink-0 text-faint" />
            </Link></li>
          ))}
        </ul>
      )}
    </Page>
  );
}
