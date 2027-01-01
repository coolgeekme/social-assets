import path from "node:path";
import type { NextConfig } from "next";

const root = path.join(import.meta.dirname, "..");      // sports/ and content/ are shared with the worker

export default {
  turbopack: { root },
  outputFileTracingRoot: root,
  poweredByHeader: false,
  devIndicators: false,
  async headers() {
    return [{ source: "/api/:path*", headers: [{ key: "Content-Security-Policy", value: "default-src 'none'; frame-ancestors 'none'" }] }, {
      source: "/:path*",                                          // pages get their content policy in src/proxy.ts
      headers: [
        { key: "Strict-Transport-Security", value: "max-age=31536000" },   // browsers ignore it on http://
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },   // YouTube's player needs an origin
        { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
      ],
    }];
  },
} satisfies NextConfig;
