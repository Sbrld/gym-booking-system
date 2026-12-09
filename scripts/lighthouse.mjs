// Lighthouse (mobile preset) for the main pages, logged in where needed.
// Usage: node scripts/lighthouse.mjs <baseUrl> <outJson>
// Lighthouse itself runs through `npx lighthouse` (not a project dependency).
import { chromium } from "playwright";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const BASE = (process.argv[2] || "http://127.0.0.1:8011").replace(/\/$/, "");
const OUT = process.argv[3] || "design-review/lighthouse.json";
const CHROME = chromium.executablePath();

async function cookieFor(who) {
  if (!who) return null;
  const b = await chromium.launch();
  const p = await b.newPage();
  await p.goto(`${BASE}/login`);
  await p.fill('input[name="email"]', who);
  await p.fill('input[name="password"]', "1234");
  await Promise.all([p.waitForNavigation(), p.locator('form[action="/login"] button').last().click()]);
  const c = (await p.context().cookies()).map((x) => `${x.name}=${x.value}`).join("; ");
  await b.close();
  return c;
}

const targets = [
  { name: "login", url: "/login", who: null },
  { name: "home", url: "/", who: "iskander@kbtu.kz" },
  { name: "admin", url: "/admin", who: "aldair@kbtu.kz" },
  { name: "stats", url: "/stats", who: "aldair@kbtu.kz" },
];
const results = {};
for (const t of targets) {
  const cookie = await cookieFor(t.who);
  const tmp = path.join(os.tmpdir(), `lh-${t.name}-${Date.now()}.json`);
  const args = ["-y", "lighthouse@12", BASE + t.url, "--quiet", "--output=json", `--output-path=${tmp}`,
    `--chrome-path=${CHROME}`, "--chrome-flags=--headless=new --no-sandbox",
    "--only-categories=performance,accessibility,best-practices,seo"];
  if (cookie) {  // a file, not inline JSON: shells mangle quotes on Windows
    const hdr = path.join(os.tmpdir(), `lh-headers-${t.name}.json`);
    fs.writeFileSync(hdr, JSON.stringify({ Cookie: cookie }));
    args.push(`--extra-headers=${hdr}`);
  }
  try {
    execFileSync(process.platform === "win32" ? "npx.cmd" : "npx", args, { stdio: "inherit", shell: process.platform === "win32" });
  } catch (e) {
    if (!fs.existsSync(tmp)) { console.error("lighthouse failed for", t.name); continue; }
  }
  const r = JSON.parse(fs.readFileSync(tmp, "utf8"));
  const a = r.audits;
  results[t.name] = {
    performance: Math.round(r.categories.performance.score * 100),
    accessibility: Math.round(r.categories.accessibility.score * 100),
    bestPractices: Math.round(r.categories["best-practices"].score * 100),
    seo: Math.round(r.categories.seo.score * 100),
    fcp: a["first-contentful-paint"].displayValue,
    lcp: a["largest-contentful-paint"].displayValue,
    tbt: a["total-blocking-time"].displayValue,
    cls: a["cumulative-layout-shift"].displayValue,
    transfer: a["total-byte-weight"].displayValue,
    domSize: a["dom-size"].displayValue,
    failed: Object.values(a).filter((x) => x.score !== null && x.score < 0.9 && x.scoreDisplayMode === "binary").map((x) => x.id),
  };
  console.log(t.name, JSON.stringify(results[t.name]));
  fs.rmSync(tmp, { force: true });
}
fs.writeFileSync(OUT, JSON.stringify(results, null, 2));
