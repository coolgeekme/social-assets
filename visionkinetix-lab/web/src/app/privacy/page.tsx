import Link from "next/link";
import { Logo } from "@/components/ui";
import { filmOpen, isPublic, mailOn, operator } from "@/lib/config";

export const dynamic = "force-dynamic";
export const metadata = { title: "Privacy" };

/** Describes what this software does, and only that. It is not a legal policy; docs/DEPLOY.md says what still needs a lawyer. */
export default function Privacy() {
  const o = operator(), s3 = process.env.STORAGE === "s3", closed = !filmOpen(), H = ({ children }: { children: React.ReactNode }) => <h2 className="mt-10 mb-3 text-3xl">{children}</h2>, L = ({ children }: { children: React.ReactNode }) => <ul className="list-disc space-y-1.5 pl-5 text-dim">{children}</ul>;
  return (
    <main className="mx-auto max-w-2xl px-5 py-8">
      <Link href="/" className="mb-10 inline-block"><Logo /></Link>
      <h1 className="text-5xl">Privacy</h1>
      <p className="mt-4">{o.name ? `${o.name} runs this site.` : "Whoever runs this site hasn't added their name here yet."} {o.contact && <>Questions or requests: <a className="font-bold underline" href={`mailto:${o.contact}`}>{o.contact}</a>.</>}</p>
      <H>Film</H>
      <L>
        <li>Only a parent or guardian can add film.</li>
        <li>{closed ? "This site isn't accepting film yet. The rest of this list is what happens once it does." : s3 ? "Film is uploaded to private cloud storage and analyzed on our own analyzer." : isPublic() ? "Film is uploaded to our server and analyzed there." : "Film stays on this computer."}</li>
        <li>When your browser can, it makes a small copy on your device first and sends only that. The copy has no sound and no location.</li>
        <li>The film copy, every frame and every player photo are deleted before you see the report.</li>
        <li>If analysis fails, the film is kept for up to a day so you can try again. If we ask you to point out your athlete, it waits up to 7 days. Unfinished uploads are deleted after 3 days.</li>
        <li>Film isn&apos;t sent to an AI company, used to train anything, or shown to other families.</li>
        <li>Other players in the film are followed only to understand your athlete&apos;s plays. We don&apos;t try to work out who they are, and we don&apos;t keep anything about them.</li>
      </L>
      <H>What we keep</H>
      <L>
        <li>Your name, email and a scrambled password.</li>
        <li>Your athlete&apos;s profile: name, sport, position, level, jersey number and gear colors.</li>
        <li>Reports with the time of each play, drill results, goals, and which training videos were saved or hidden.</li>
        <li>Internet addresses for up to a day, to stop password guessing.</li>
      </L>
      <H>Who else is involved</H>
      <L>
        <li>Training videos play from YouTube in its privacy-enhanced mode. YouTube sees that the video was watched.</li>
        <li>If you share a Dropbox or Google Drive link, that company sees us download the file.</li>
        {mailOn() && <li>An email service delivers account emails. It sees your email address, never film or reports.</li>}
        <li>No ads and no tracking. The only cookies keep you signed in and remember which athlete you picked.</li>
      </L>
      <H>Young athletes</H>
      <L><li>An athlete&apos;s own login needs a code from their parent, and is for ages 13 and up.</li><li>Parents can see everything their athlete can.</li></L>
      <H>Delete it</H>
      <p className="text-dim">A parent can delete a film, an athlete or the whole account in Settings at any time. It&apos;s removed right away. Database backups can hold older copies until they expire.</p>
    </main>
  );
}
