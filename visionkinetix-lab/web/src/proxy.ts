import { type NextRequest, NextResponse } from "next/server";

/** Page security headers. Set per request because the storage address is a setting, and next.config.ts is fixed when the app is built. */
export function proxy(_req: NextRequest) {
  const r = NextResponse.next(), dev = process.env.NODE_ENV !== "production";
  r.headers.set("Content-Security-Policy", [
    "default-src 'self'",
    `script-src 'self' 'unsafe-inline'${dev ? " 'unsafe-eval'" : ""}`,
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob: https://i.ytimg.com",
    "media-src 'self' blob:",
    "font-src 'self'",
    `connect-src 'self' ${process.env.S3_PUBLIC_ORIGIN ?? ""}${dev ? " ws:" : ""}`,
    "frame-src https://www.youtube-nocookie.com",
    "object-src 'none'", "frame-ancestors 'none'", "base-uri 'self'", "form-action 'self'",
  ].join("; "));
  return r;
}

// Never /api: a proxy step would hold film parts in memory.
export const config = { matcher: ["/((?!api/|_next/|.*\\.[a-z0-9]+$).*)"] };
