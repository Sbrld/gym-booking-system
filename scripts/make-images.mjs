// Renders the social preview (og.png) and the touch icon from HTML, in the site's own fonts.
// Usage: node scripts/make-images.mjs   (writes into gym/static/gym/)
import { chromium } from "playwright";
import path from "node:path";
import fs from "node:fs";
const dir = path.resolve("gym/static/gym");
const font = "data:font/woff2;base64," + fs.readFileSync(path.join(dir, "fonts/archivo-var-latin.woff2")).toString("base64");
const css = `@font-face{font-family:A;src:url("${font}");font-weight:100 900;font-stretch:62% 125%}
*{margin:0;box-sizing:border-box}body{font-family:A,sans-serif;-webkit-font-smoothing:antialiased}`;
const bar = `<svg viewBox="0 0 24 24" fill="none" stroke="#121211" stroke-width="2.25" stroke-linecap="round"><path d="M6.5 7v10M17.5 7v10M3.5 9.5v5M20.5 9.5v5M6.5 12h11"/></svg>`;
const og = `<style>${css}
body{width:1200px;height:630px;background:#121211;color:#f1f1ed;padding:72px 80px;position:relative;overflow:hidden}
.mark{width:72px;height:72px;border-radius:18px;background:#d4f53c;display:grid;place-items:center}.mark svg{width:46px;height:46px}
h1{margin-top:56px;font-size:96px;line-height:.95;font-weight:780;font-stretch:118%;letter-spacing:-.03em}
p{margin-top:28px;font-size:32px;color:#c9c9c3;max-width:860px;line-height:1.3}
.grid{position:absolute;inset:auto 0 0 0;height:220px;background-image:linear-gradient(to right,rgb(255 255 255/.07) 1px,transparent 1px),linear-gradient(to bottom,rgb(255 255 255/.07) 1px,transparent 1px);background-size:64px 40px;-webkit-mask-image:linear-gradient(transparent,#000)}
.tag{position:absolute;right:80px;top:84px;background:#d4f53c;color:#121211;font-weight:700;font-size:24px;padding:8px 16px;border-radius:6px}
</style><div class="mark">${bar}</div><span class="tag">Timetable</span><h1>Gym Booking<br>System</h1><p>Book a training, pay from your wallet, cancel with an automatic refund.</p><div class="grid"></div>`;
const icon = `<style>${css}body{width:180px;height:180px;background:#d4f53c;display:grid;place-items:center}svg{width:116px;height:116px}</style>${bar}`;
const b = await chromium.launch();
for (const [name, html, w, h] of [["og.png", og, 1200, 630], ["apple-touch-icon.png", icon, 180, 180]]) {
  const p = await b.newPage({ viewport: { width: w, height: h } });
  await p.setContent(html);
  await p.evaluate(() => document.fonts.ready);
  await p.screenshot({ path: path.join(dir, name) });
  console.log("wrote", name);
}
await b.close();
