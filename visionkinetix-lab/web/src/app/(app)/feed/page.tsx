import { Feed } from "@/components/feed";
import { Page } from "@/components/shell";
import { Empty } from "@/components/ui";
import { need } from "@/lib/auth";
import { feed } from "@/lib/queries";

export const metadata = { title: "Feed" };
export default async function FeedPage() {
  const { athlete } = await need(), { items } = await feed(athlete);
  if (!items.length) return <Page><Empty title="No training yet">Training for this sport isn&apos;t built yet. Basketball is ready now.</Empty></Page>;
  return <main><h1 className="sr-only">Training feed</h1><Feed items={items} demo={athlete.is_demo} /></main>;
}
