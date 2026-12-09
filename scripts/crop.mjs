// Crop a region of a (tall) screenshot for review.
// Usage: node scripts/crop.mjs <in.png> <out.png> <y> [height] [x] [width]
import { chromium } from "playwright";
import fs from "node:fs";

const [inp, out, y = "0", h = "1400", x = "0", w] = process.argv.slice(2);
const browser = await chromium.launch();
const page = await browser.newPage();
const data = "data:image/png;base64," + fs.readFileSync(inp).toString("base64");
await page.setContent(`<body style="margin:0"><img id="i" style="display:block"></body>`);
await page.evaluate((src) => new Promise((ok) => { const i = document.getElementById("i"); i.onload = ok; i.src = src; }), data);
const nat = await page.evaluate(() => { const i = document.getElementById("i"); return [i.naturalWidth, i.naturalHeight]; });
const width = w ? +w : nat[0] - +x;
await page.setViewportSize({ width: nat[0], height: 900 });
await page.screenshot({ path: out, clip: { x: +x, y: +y, width, height: Math.min(+h, nat[1] - +y) }, fullPage: true });
await browser.close();
console.log(out, nat);
