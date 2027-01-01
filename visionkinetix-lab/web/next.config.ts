import path from "node:path";
import type { NextConfig } from "next";

const root = path.join(import.meta.dirname, "..");      // sports/ and content/ are shared with the worker
const s3 = process.env.S3_PUBLIC_ORIGIN ?? "";
const dev = process.env.NODE_ENV !== "production";

const csp = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${dev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob: https://i.ytimg.com",
  "media-src 'self' blob:",
  "font-src 'self'",
  `connect-src 'self' ${s3}${dev ? " ws:" : ""}`,
  "frame-src https://www.youtube-nocookie.com",
  "frame-ancestors 'none'", "base-uri 'self'", "form-action 'self'",
].join("; ");

export default {
  turbopack: { root },
  outputFileTracingRoot: root,
  poweredByHeader: false,
  devIndicators: false,
  async headers() {
    return [{
      source: "/:path*",
      headers: [
        { key: "Content-Security-Policy", value: csp },
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },   // YouTube's player needs an origin
        { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
      ],
    }];
  },
} satisfies NextConfig;
