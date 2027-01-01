// Draws the PWA icons from one SVG. usage: node scripts/icons.mjs
import { createRequire } from "node:module";
const { chromium } = createRequire(import.meta.url)("playwright");
const svg = (pad) => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" width="100%" height="100%"><rect width="32" height="32" fill="#FF3B30"/><g transform="translate(16 16) scale(${pad}) translate(-16 -16)"><path d="M6 9l6 14 4-9m0 0 4 9 6-14M16 14V9" fill="none" stroke="#0A0A0A" stroke-width="3" stroke-linejoin="round"/></g></svg>`;
const b = await chromium.launch();
for (const [n, s, p] of [["icon-192", 192, 1], ["icon-512", 512, 1], ["icon-maskable", 512, 0.72]]) { const g = await b.newPage({ viewport: { width: s, height: s } }); await g.setContent(`<body style="margin:0;width:${s}px;height:${s}px">${svg(p)}`); await g.screenshot({ path: `public/${n}.png` }); await g.close(); }
await b.close();
