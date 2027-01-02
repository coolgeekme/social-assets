/** Settings that change how a public site behaves. Read when used, never at build time, so one build runs anywhere. */
const num = (k: string, d: number) => { const v = process.env[k]; return v && Number.isFinite(Number(v)) ? Number(v) : d; };

/** An https:// address means strangers can reach it, so limits turn on and the server folder picker turns off. */
export const isPublic = () => (process.env.APP_URL ?? "").startsWith("https://");
/** STORAGE=off: the site is up, but there is nowhere safe to put film yet, so it isn't accepted. */
export const filmOpen = () => process.env.STORAGE !== "off";
export const mailOn = () => !!process.env.SMTP_URL && !!process.env.MAIL_FROM;
export const signupCode = () => process.env.SIGNUP_CODE?.trim() || null;
export const operator = () => ({ name: process.env.OPERATOR_NAME?.trim() || null, contact: process.env.CONTACT_EMAIL?.trim() || null });

export const limits = () => ({
  perWeek: num("MAX_FILMS_PER_WEEK", isPublic() ? 4 : Infinity),     // per family
  atOnce: num("MAX_FILMS_AT_ONCE", isPublic() ? 2 : Infinity),       // per family, uploading or waiting
  inLine: num("MAX_FILMS_IN_LINE", isPublic() ? 50 : Infinity),      // whole site
  gb: num("MAX_FILM_GB", 60),
});

/** What's wrong with the settings. `fatal` stops the server; `warn` is printed when it starts. */
export function problems(e: NodeJS.ProcessEnv = process.env): { fatal: string[]; warn: string[] } {
  const fatal: string[] = [], warn: string[] = [], url = e.APP_URL ?? "", pub = url.startsWith("https://"), here = /^http:\/\/(localhost|127\.0\.0\.1|\[::1\])(:|\/|$)/.test(url);
  if (!e.DATABASE_URL) fatal.push("DATABASE_URL is missing.");
  if (!/^https?:\/\/[^/]+\/?$/.test(url)) fatal.push("APP_URL must be the address people open, like https://lab.example.com, with nothing after it.");
  if (e.STORAGE && !["local", "s3", "off"].includes(e.STORAGE)) fatal.push("STORAGE must be local, s3 or off.");
  if (e.STORAGE === "s3") for (const k of ["S3_BUCKET", "S3_PUBLIC_ORIGIN"]) if (!e[k]) fatal.push(`${k} is missing, and STORAGE is s3.`);
  if (e.VERCEL && !["s3", "off"].includes(e.STORAGE ?? "")) fatal.push("Vercel can't receive or keep film. Set STORAGE=s3, or STORAGE=off to open the site without film.");
  if (e.STORAGE === "off") warn.push("Film is closed (STORAGE=off). People can sign up and see training, but can't add a game.");
  if (!pub && !here && !fatal.some((x) => x.startsWith("APP_URL"))) warn.push("APP_URL isn't https, so passwords and film travel unprotected. Only use this on your own computer.");
  if (pub && !(e.SMTP_URL && e.MAIL_FROM)) warn.push("Email is off (SMTP_URL, MAIL_FROM). Nobody can reset a forgotten password, and email addresses aren't confirmed.");
  if (pub && !(e.OPERATOR_NAME && e.CONTACT_EMAIL)) warn.push("The privacy page doesn't say who runs this site. Set OPERATOR_NAME and CONTACT_EMAIL.");
  if (pub && e.VK_INBOX_DIR) warn.push("VK_INBOX_DIR is ignored on a public site, because every parent could see the files in it.");
  if (pub && !e.CRON_SECRET) warn.push("CRON_SECRET is missing, so training videos that go offline won't be removed automatically.");
  return { fatal, warn };
}
