import { type ChildProcess, execFileSync, spawn } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import path from "node:path";
import { Client } from "pg";
import { migrate } from "../scripts/migrate";

const ROOT = path.resolve(import.meta.dirname, "../.."), OUT = path.join(ROOT, "bench/out"), BASE = process.env.TEST_DATABASE_URL ?? "postgres://vklab:vklab@localhost:5432/postgres";
export const DATA = path.join(OUT, "e2e-data"), CLIP = process.env.VK_E2E_FILM ?? path.join(OUT, "e2e-clip.mp4"), DB = BASE.replace(/\/[^/]*$/, "/vklab_e2e");

const SOAK = !!process.env.VK_SOAK_GB;
const webEnv = () => ({ ...process.env, DATABASE_URL: DB, VK_DATA_DIR: DATA, VK_INBOX_DIR: path.join(DATA, "inbox"), APP_URL: "http://localhost:3210", STORAGE: "local", PORT: "3210", VK_PART_MB: SOAK ? "16" : "1", NEXT_TELEMETRY_DISABLED: "1" });
export const startWeb = () => { const c = spawn("node", ["node_modules/next/dist/bin/next", "start", "-p", "3210"], { cwd: path.join(ROOT, "web"), env: webEnv(), stdio: ["ignore", "pipe", "pipe"] }); writeFileSync(PID, String(c.pid)); return c; };
const PID = path.join(OUT, "e2e-web.pid");
/** Pulls the plug on the web server, like a crash or a power cut. */
export const killWeb = () => process.kill(Number(readFileSync(PID, "utf8")), "SIGKILL");

/** Real server, real worker, real PostgreSQL, real video analysis. Only the film is computer-generated. */
export default async function setup() {
  if (!SOAK && !existsSync(CLIP)) throw new Error(`No test film at ${CLIP}. Make one with: python bench/demo.py clip (see README)`);
  const admin = new Client({ connectionString: BASE });
  await admin.connect(); await admin.query("drop database if exists vklab_e2e with (force)"); await admin.query("create database vklab_e2e"); await admin.end();
  await migrate(DB); rmSync(DATA, { recursive: true, force: true }); mkdirSync(DATA, { recursive: true });
  const env = webEnv();
  mkdirSync(env.VK_INBOX_DIR);
  if (!existsSync(path.join(ROOT, "web/.next/BUILD_ID"))) execFileSync("npx", ["next", "build"], { cwd: path.join(ROOT, "web"), stdio: "inherit", env });
  const kids: ChildProcess[] = [], log = (n: string, c: ChildProcess) => { let s = ""; for (const o of [c.stdout, c.stderr]) o?.on("data", (d) => { s += d; writeFileSync(path.join(OUT, `e2e-${n}.log`), s); }); kids.push(c); };
  log("web", startWeb());
  if (!SOAK && !process.env.VK_NO_WORKER) log("worker", spawn(process.env.VK_PYTHON ?? "python3", ["-m", "vklab", "worker", "--fps", process.env.VK_E2E_FPS ?? "15"], { cwd: path.join(ROOT, "worker"), env }));
  for (let i = 0; ; i++) { try { if ((await fetch("http://localhost:3210/login")).ok) break; } catch { /* not up yet */ } if (i > 60) throw new Error("web server never started; see bench/out/e2e-web.log"); await new Promise((r) => setTimeout(r, 500)); }
  return () => { for (const k of kids) k.kill("SIGTERM"); try { process.kill(Number(readFileSync(PID, "utf8")), "SIGTERM"); } catch { /* already gone */ } if (SOAK) rmSync(DATA, { recursive: true, force: true }); };
}
