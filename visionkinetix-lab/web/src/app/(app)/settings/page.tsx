import Link from "next/link";
import { AthleteForm } from "@/components/athlete-form";
import { DangerButton, InviteButton, SignOut, SwitchAthlete } from "@/components/settings-client";
import { Page } from "@/components/shell";
import { PageHead } from "@/components/ui";
import { athletesFor, need } from "@/lib/auth";

export const metadata = { title: "Settings" };
export default async function Settings() {
  const { user, athlete } = await need(), all = await athletesFor(user), parent = user.role === "parent", H = ({ children }: { children: React.ReactNode }) => <h2 className="mb-4 text-3xl">{children}</h2>;
  return (
    <Page>
      <PageHead title="Settings">{user.email}</PageHead>
      <div className="space-y-12">
        {parent && <section><H>Athlete</H><div className="mb-6 flex flex-wrap items-center gap-3">{all.length > 1 && <SwitchAthlete list={all.map(({ id, name }) => ({ id, name }))} current={athlete.id} />}<Link href="/onboarding" className="btn-line">Add another athlete</Link></div><AthleteForm key={athlete.id} initial={athlete} /></section>}
        {parent && <section><H>{athlete.name}&apos;s login</H>{athlete.user_id ? <p className="text-dim">{athlete.name} has joined. They can see reports and training, log drills, and nothing else.</p> : <><p className="mb-4 max-w-prose text-dim">Optional. They get their own feed, skills and drills. Only you can add or delete film.</p><InviteButton id={athlete.id} name={athlete.name} /></>}</section>}
        <section><H>What we keep</H><ul className="max-w-prose list-disc space-y-1.5 pl-5 text-dim"><li>Kept: this profile, reports with times, drill results, saved videos.</li><li>Deleted after each analysis: the film copy, every frame, every player photo.</li><li>Film is analyzed by our own software. It isn&apos;t sent to any AI company or used to train anything.</li><li>Training videos play from YouTube, which sees that you watched them.</li></ul><p className="mt-4"><Link className="font-bold underline" href="/privacy">Full privacy page</Link></p></section>
        {parent && <section><H>Delete</H><div className="flex flex-wrap gap-3"><DangerButton url={`/api/athletes/${athlete.id}`} label={`Delete ${athlete.name}`} ask={`Delete ${athlete.name}, all film and all reports? This can't be undone.`} to="/feed" /><DangerButton url="/api/account" label="Delete my account" ask="Delete your account, every athlete, all film and all reports? This can't be undone." to="/" /></div></section>}
        <SignOut />
      </div>
    </Page>
  );
}
