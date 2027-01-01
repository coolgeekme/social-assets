import { parent, route } from "@/lib/http";
import { inboxDir, inboxFiles } from "@/lib/inbox";

export const GET = route(async () => { await parent(); return { on: !!inboxDir(), files: await inboxFiles() }; });
