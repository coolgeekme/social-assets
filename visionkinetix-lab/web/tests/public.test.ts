import { type ChildProcess, spawn } from "node:child_process";
import { existsSync } from "node:fs";
import path from "node:path";
import { Client } from "pg";
import { SMTPServer } from "smtp-server";
import { afterAll, beforeAll, expect, test } from "vitest";
import { migrate } from "../scripts/migrate";
import { problems } from "../src/lib/config";

// The built app with public-site settings, a real database and a local mail server. Needs `npm run build` and PostgreSQL.
const WEB = path.resolve(import.meta.dirname, ".."), BASE = process.env.TEST_DATABASE_URL ?? "postgres://vklab:vklab@localhost:5432/postgres", NAME = `vkpub_${process.pid}`, DB = BASE.replace(/\/[^/]*$/, `/${NAME}`);
const PORT = 3290, SITE = "https://lab.test", mails: { to: string; text: string }[] = [];
const admin = new Client({ connectionString: BASE, connectionTimeoutMillis: 2000 }), up = existsSync(path.join(WEB, ".next/BUILD_ID")) && (await admin.connect().then(() => true, () => false));
const ENV = { ...process.env, NODE_ENV: "production" as const, DATABASE_URL: DB, APP_URL: SITE, STORAGE: "local", VK_DATA_DIR: path.join(WEB, "../bench/out/public-data"), VK_INBOX_DIR: WEB, SMTP_URL: "smtp://127.0.0.1:3291", MAIL_FROM: "Lab <lab@lab.test>", SIGNUP_CODE: "early-bird", OPERATOR_NAME: "Test Operator", CONTACT_EMAIL: "help@lab.test", S3_PUBLIC_ORIGIN: "https://bucket.test", MAX_FILMS_PER_WEEK: "2", MAX_FILMS_AT_ONCE: "5" };
const start = (env: NodeJS.ProcessEnv, port: number) => spawn("node", ["node_modules/next/dist/bin/next", "start", "-p", String(port)], { cwd: WEB, env, stdio: ["ignore", "pipe", "pipe"] });
let web: ChildProcess, smtp: SMTPServer, db: Client;

beforeAll(async () => {
  if (!up) return;
  await admin.query(`create database ${NAME}`); await migrate(DB); db = new Client({ connectionString: DB }); await db.connect();
  smtp = new SMTPServer({ authOptional: true, disabledCommands: ["STARTTLS"], onData(s, sess, done) { let b = ""; s.on("data", (d) => (b += d)); s.on("end", () => { mails.push({ to: sess.envelope.rcptTo[0].address, text: b.replace(/=\r\n/g, "").replace(/=3D/g, "=") }); done(); }); } });
  await new Promise<void>((r) => smtp.listen(3291, "127.0.0.1", r)); web = start(ENV, PORT);
  for (let i = 0; i < 60; i++) { if (await fetch(`http://127.0.0.1:${PORT}/api/health`).then((r) => r.ok, () => false)) return; await new Promise((r) => setTimeout(r, 250)); }
  throw new Error("the web app never started");
}, 30000);
afterAll(async () => { web?.kill(); smtp?.close(() => undefined); await db?.end(); if (up) { await admin.query(`drop database if exists ${NAME} with (force)`); await admin.end(); } });

class Person {
  jar: Record<string, string> = {};
  constructor(public ip: string) {}
  async req(method: string, url: string, json?: unknown, h: Record<string, string> = {}) {
    const r = await fetch(`http://127.0.0.1:${PORT}${url}`, { method, redirect: "manual", body: json === undefined ? undefined : JSON.stringify(json), headers: { origin: SITE, "x-forwarded-for": this.ip, cookie: Object.entries(this.jar).map(([k, v]) => `${k}=${v}`).join("; "), ...h } });
    for (const c of r.headers.getSetCookie()) { const [k, v] = c.split(";")[0].split("="); this.jar[k] = v; }
    const t = await r.text(); let j: Record<string, unknown> = {}; try { j = JSON.parse(t); } catch { /* a page */ } return { status: r.status, j, text: t, headers: r.headers };
  }
}
const PW = "long enough password", mail = async (to: string, word: string) => { for (let i = 0; i < 40; i++) { const m = mails.findLast((x) => x.to === to && x.text.includes(word)); if (m) return m.text.match(/https:\/\/\S+token=([\w-]+)/)!; await new Promise((r) => setTimeout(r, 50)); } throw new Error(`no ${word} mail for ${to}`); };
const FILM = { title: "vs Test", source: "link", url: "https://www.dropbox.com/s/abc/game.mp4?dl=0", team_color: "white", rights: true }, KID = { name: "Kid", sport: "basketball", position: "PG", level: "JV", consent: true };
const parent = async (email: string, ip: string) => { const p = new Person(ip), r = await p.req("POST", "/api/auth/signup", { name: "P", email, password: PW, code: "early-bird" }); expect(r.status, r.text).toBe(200); return p; };
const verified = async (email: string, ip: string) => { const p = await parent(email, ip), [, t] = await mail(email, "/verify"); expect((await p.req("POST", "/api/auth/verify", { token: t })).status).toBe(200); expect((await p.req("POST", "/api/athletes", KID)).status).toBe(200); return p; };

test.skipIf(!up)("signing up needs the access code, and the cookie is secure", async () => {
  const p = new Person("198.51.100.1"); expect((await p.req("POST", "/api/auth/signup", { name: "P", email: "a@x.test", password: PW })).status).toBe(403);
  const r = await p.req("POST", "/api/auth/signup", { name: "P", email: "a@x.test", password: PW, code: "early-bird" }); expect(r.status).toBe(200); expect(r.headers.get("set-cookie")).toMatch(/Secure/i);
  expect((await p.req("GET", "/signup")).text).toContain("Access code");
});

test.skipIf(!up)("film waits for a confirmed email; the link points at this site and works once", async () => {
  const p = await parent("b@x.test", "198.51.100.2"); await p.req("POST", "/api/athletes", KID);
  expect((await p.req("POST", "/api/films", FILM)).j.code).toBe("unverified");
  const [link, t] = await mail("b@x.test", "/verify"); expect(link.startsWith(`${SITE}/verify?token=`)).toBe(true);
  expect((await p.req("GET", `/verify?token=${t}`)).status).toBe(200);                       // a mail scanner opening it doesn't use it up
  expect((await new Person("9.9.9.9").req("POST", "/api/auth/verify", { token: t })).status).toBe(200);
  expect((await p.req("POST", "/api/auth/verify", { token: t })).status).toBe(404); expect((await p.req("POST", "/api/films", FILM)).status).toBe(200);
});

test.skipIf(!up)("weekly limit holds after deleting films and with many requests at once", async () => {
  const p = await verified("c@x.test", "198.51.100.3"), r = await Promise.all(Array.from({ length: 6 }, () => p.req("POST", "/api/films", FILM))), ok = r.filter((x) => x.status === 200);
  expect(ok.length).toBe(2); expect(r.filter((x) => x.status === 429).length).toBe(4);
  for (const x of ok) expect((await p.req("DELETE", `/api/films/${x.j.id}`)).status).toBe(200);
  expect((await p.req("POST", "/api/films", FILM)).j.code).toBe("week_limit");
});

test.skipIf(!up)("an upload that never finished doesn't count", async () => {
  const p = await verified("d@x.test", "198.51.100.4"), n = async () => (await db.query("select count(*)::int as n from film_uses u join users x on x.id = u.owner_id where x.email = 'd@x.test'")).rows[0].n;
  const f = (await p.req("POST", "/api/films", { ...FILM, source: "upload", url: undefined })).j.id; expect(await n()).toBe(0);
  expect((await p.req("POST", `/api/films/${f}/upload`, { name: "a.mp4", size: 5e6, fingerprint: "abcdefgh" })).status).toBe(200); expect(await n()).toBe(1);
  await p.req("DELETE", `/api/films/${f}`); expect(await n()).toBe(0);
});

test.skipIf(!up)("the server's own folders can't be listed", async () => {
  const p = await verified("e@x.test", "198.51.100.5"); expect((await p.req("GET", "/api/inbox")).j).toEqual({ on: false, files: [] });
  expect((await p.req("POST", "/api/films", { ...FILM, source: "inbox", inbox_file: "package.json" })).status).toBe(400);
});

test.skipIf(!up)("password reset: same answer for unknown emails, one use, signs out everywhere", async () => {
  const p = await verified("f@x.test", "198.51.100.6"), q = new Person("198.51.100.7");
  const a = await q.req("POST", "/api/auth/forgot", { email: "f@x.test" }), b = await q.req("POST", "/api/auth/forgot", { email: "nobody@x.test" }); expect([a.status, a.text]).toEqual([b.status, b.text]);
  const [, t] = await mail("f@x.test", "/reset"); expect(mails.some((m) => m.to === "nobody@x.test")).toBe(false);
  expect((await q.req("POST", "/api/auth/verify", { token: t })).status).toBe(404);           // a reset link is only a reset link
  expect((await q.req("POST", "/api/auth/reset", { token: t, password: "a brand new password" })).status).toBe(200); expect((await q.req("POST", "/api/auth/reset", { token: t, password: "a brand new password" })).status).toBe(404);
  expect((await p.req("POST", "/api/athletes", KID)).status).toBe(401); expect((await new Person("1.1.1.1").req("POST", "/api/auth/login", { email: "f@x.test", password: PW })).status).toBe(401);
});

test.skipIf(!up)("guessing passwords is slowed even with a made-up address, and doesn't lock the family out", async () => {
  await verified("g@x.test", "198.51.100.8"); let last = 0;
  for (let i = 0; i < 11; i++) last = (await new Person(`10.0.0.${i}, 203.0.113.5`).req("POST", "/api/auth/login", { email: "g@x.test", password: "wrong wrong" })).status;
  expect(last).toBe(429); expect((await new Person("198.51.100.8").req("POST", "/api/auth/login", { email: "g@x.test", password: PW })).status).toBe(200);
});

test.skipIf(!up)("athletes under 13 can't make their own login", async () => {
  const p = await verified("h@x.test", "198.51.100.9"), a = (await db.query("select a.id from athletes a join users u on u.id = a.owner_id where u.email = 'h@x.test'")).rows[0].id, code = (await p.req("POST", `/api/athletes/${a}/invite`)).j.code, me = { code, name: "Kid", email: "kid@x.test", password: PW }, k = new Person("198.51.100.10");
  expect((await k.req("POST", "/api/auth/join", me)).status).toBe(400); expect((await k.req("POST", "/api/auth/join", { ...me, age13: true })).status).toBe(200);
  expect((await k.req("POST", "/api/films", FILM)).j.code).toBe("parent_only");
});

test.skipIf(!up)("pages use this server's settings, other sites are refused, health reports the analyzer", async () => {
  const p = new Person("198.51.100.11"), r = await p.req("GET", "/login"); expect(r.headers.get("content-security-policy")).toContain("connect-src 'self' https://bucket.test"); expect(r.text).toContain("/forgot");
  const v = (await p.req("GET", "/privacy")).text; expect(v).toContain("Test Operator"); expect(v).toContain("help@lab.test");
  expect((await p.req("POST", "/api/auth/login", { email: "a@x.test", password: PW }, { origin: "https://evil.test" })).status).toBe(403);
  expect((await p.req("GET", "/api/health")).j).toEqual({ ok: true, analyzer: false }); await db.query("insert into workers (name, version) values ('w', '1')"); expect((await p.req("GET", "/api/health")).j).toEqual({ ok: true, analyzer: true });
});

test.skipIf(!up)("the server refuses to run with settings that would lose or leak film", async () => {
  const c = start({ ...ENV, APP_URL: "lab.test", STORAGE: "s3", S3_PUBLIC_ORIGIN: "" }, 3292); let s = ""; for (const o of [c.stdout!, c.stderr!]) o.on("data", (d) => (s += d));
  const ok = await new Promise<boolean>((done) => { const t = setInterval(() => fetch("http://127.0.0.1:3292/login").then((r) => { if (r.ok) done(true); }, () => undefined), 300); setTimeout(() => done(false), 5000); c.on("exit", () => done(false)); setTimeout(() => clearInterval(t), 5200); }); c.kill();
  expect(ok).toBe(false); expect(s).toContain("APP_URL must be"); expect(s).toContain("S3_BUCKET is missing");
}, 15000);

test.skipIf(!up)("with film closed the site works, but takes no film", async () => {
  const c = start({ ...ENV, STORAGE: "off", VERCEL: "1", SIGNUP_CODE: "", SMTP_URL: "" }, 3293), go = (m: string, u: string, j?: unknown, cookie = "") => fetch(`http://127.0.0.1:3293${u}`, { method: m, redirect: "manual", body: j ? JSON.stringify(j) : undefined, headers: { origin: SITE, "x-forwarded-for": "198.51.100.77", cookie } });
  try {
    for (let i = 0; i < 40; i++) { if (await go("GET", "/api/health").then((r) => r.ok, () => false)) break; await new Promise((r) => setTimeout(r, 250)); }
    let jar = ""; const keep = (r: Response) => { jar = [jar, ...r.headers.getSetCookie().map((x) => x.split(";")[0])].filter(Boolean).join("; "); return r.status; };
    expect(keep(await go("POST", "/api/auth/signup", { name: "P", email: "closed@x.test", password: PW }))).toBe(200); expect(keep(await go("POST", "/api/athletes", KID, jar))).toBe(200);
    for (const s of [FILM, { ...FILM, source: "upload", url: undefined }]) expect((await go("POST", "/api/films", s, jar)).status).toBe(503);
    expect(await (await go("GET", "/film/new", undefined, jar)).text()).toContain("open yet"); expect((await go("GET", "/feed", undefined, jar)).status).toBe(200); expect((await go("DELETE", "/api/account", undefined, jar)).status).toBe(200);
  } finally { c.kill(); }
}, 20000);

test("settings check", () => {
  const ok = { DATABASE_URL: "x", APP_URL: "https://lab.test", SMTP_URL: "x", MAIL_FROM: "x", OPERATOR_NAME: "x", CONTACT_EMAIL: "x", CRON_SECRET: "x" } as unknown as NodeJS.ProcessEnv;
  expect(problems(ok)).toEqual({ fatal: [], warn: [] }); expect(problems({ ...ok, APP_URL: "http://localhost:3000", SMTP_URL: "" })).toEqual({ fatal: [], warn: [] });
  expect(problems({ ...ok, VERCEL: "1" }).fatal).toHaveLength(1); expect(problems({ ...ok, VERCEL: "1", STORAGE: "off" })).toMatchObject({ fatal: [], warn: [expect.stringContaining("closed")] }); expect(problems({ ...ok, APP_URL: "http://lab.test" }).warn).toHaveLength(1); expect(problems({ ...ok, SMTP_URL: "", CONTACT_EMAIL: "", VK_INBOX_DIR: "/x", CRON_SECRET: "" }).warn).toHaveLength(4);
});

