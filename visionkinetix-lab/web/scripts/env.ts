import { existsSync } from "node:fs";
import path from "node:path";

export function loadEnv() { const f = path.join(import.meta.dirname, "../.env.local"); if (existsSync(f)) process.loadEnvFile(f); }
