import { athletesFor, selectAthlete } from "@/lib/auth";
import { Fail, route, user } from "@/lib/http";

export const POST = route<{ id: string }>(async (_req, { id }) => {
  if (!(await athletesFor(await user())).some((a) => a.id === id)) throw new Fail(404, "Athlete not found.");
  await selectAthlete(id);
});
