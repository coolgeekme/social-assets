import { Pool, type PoolClient, type QueryResultRow } from "pg";

const g = globalThis as unknown as { vkPool?: Pool };

export function pool(): Pool {
  if (!g.vkPool) {
    const url = process.env.DATABASE_URL;
    if (!url) throw new Error("DATABASE_URL is not set. Copy web/.env.example to web/.env.local.");
    g.vkPool = new Pool({ connectionString: url, max: 8 });
  }
  return g.vkPool;
}

export async function q<T extends QueryResultRow>(sql: string, args: unknown[] = []): Promise<T[]> {
  return (await pool().query<T>(sql, args)).rows;
}

export async function one<T extends QueryResultRow>(sql: string, args: unknown[] = []): Promise<T | null> {
  return (await q<T>(sql, args))[0] ?? null;
}

export async function tx<T>(fn: (c: PoolClient) => Promise<T>): Promise<T> {
  const c = await pool().connect();
  try {
    await c.query("begin");
    const r = await fn(c);
    await c.query("commit");
    return r;
  } catch (e) {
    await c.query("rollback");
    throw e;
  } finally {
    c.release();
  }
}
