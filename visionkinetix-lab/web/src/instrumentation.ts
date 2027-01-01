export async function register() {
  if (process.env.NEXT_RUNTIME !== "nodejs") return;
  const { problems } = await import("./lib/config"), p = problems();
  for (const w of p.warn) console.warn("settings:", w);
  if (p.fatal.length) throw new Error(`This server can't start with these settings:\n  ${p.fatal.join("\n  ")}\nSee docs/DEPLOY.md.`);
}
