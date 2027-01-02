import { redirect } from "next/navigation";
import { ResendVerify } from "@/components/auth-forms";
import { NewFilm } from "@/components/new-film";
import { Page } from "@/components/shell";
import { Empty, PageHead } from "@/components/ui";
import { need } from "@/lib/auth";
import { filmOpen, mailOn } from "@/lib/config";
import { inboxDir, inboxFiles } from "@/lib/inbox";
import { sport } from "@/lib/sports";

export const metadata = { title: "Add film" };
export default async function NewFilmPage() {
  const { user, athlete } = await need();
  if (user.role !== "parent") redirect("/film");
  if (sport(athlete.sport).analysis !== "available") return <Page><Empty title={`${sport(athlete.sport).name} film isn't ready`}>Film analysis works for basketball today. The profile is saved for when this sport is added.</Empty></Page>;
  if (!filmOpen()) return <Page><Empty title="Film isn't open yet">We&apos;re still setting up a safe place for it. Your feed and drills work now, and they&apos;ll adjust once your first game is in.</Empty></Page>;
  if (mailOn() && !user.verified) return <Page><Empty title="Confirm your email first" action={<ResendVerify />}>We sent a link to {user.email}. Open it and you can add film.</Empty></Page>;
  return <Page><PageHead title="Add film">{athlete.jersey_number ? `We'll look for number ${athlete.jersey_number}. ` : "No jersey number is saved, so we'll ask you to point them out once. "}You don&apos;t need to tag anything.</PageHead><NewFilm inbox={!!inboxDir()} files={await inboxFiles()} /></Page>;
}
