// axe-core accessibility check of every page (light + dark, desktop + phone).
// Usage: node scripts/a11y.mjs [baseUrl] [outFile]
// Uses the same throwaway seeded database as scripts/screens.mjs.
import { chromium } from "playwright";
import AxeBuilder from "@axe-core/playwright";
import fs from "node:fs";

const BASE = (process.argv[2] || "http://127.0.0.1:8010").replace(/\/$/, "");
const OUT = process.argv[3] || "design-review/a11y.json";
const PROD = process.env.PROD_BASE;   // DEBUG=0 server, for the 404 page

const pages = [
  { role: null, urls: ["/login", "/register", "/forgot-password", "/reset-password/not-a-real-token"] },
  { role: { email: "iskander@kbtu.kz", password: "1234" }, urls: ["/", "/?q=zzzz&upcoming=1", "/?week=1", "/?q=&week=-1"] },
  { role: { email: "expired@kbtu.kz", password: "1234" }, urls: ["/"] },
  { role: { email: "aldair@kbtu.kz", password: "1234" }, urls: ["/admin", "/admin#trainings", "/admin#members", "/admin#bookings", "/admin#payments", "/stats", "/admin/audit", "/admin/audit?q=zzzz"] },
];
if (PROD) pages.push({ role: null, urls: [`${PROD}/nope-404`] });

const browser = await chromium.launch();
const report = [];
let total = 0;
for (const scheme of ["light", "dark"]) {
  for (const width of [1440, 390]) {
    for (const group of pages) {
      const ctx = await browser.newContext({ viewport: { width, height: 900 }, colorScheme: scheme });
      const page = await ctx.newPage();
      if (group.role) {
        await page.goto(`${BASE}/login`);
        await page.fill('input[name="email"]', group.role.email);
        await page.fill('input[name="password"]', group.role.password);
        await Promise.all([page.waitForNavigation(), page.click('form[action="/login"] button[type="submit"]')]);
      }
      for (const u of group.urls) {
        await page.goto(u.startsWith("http") ? u : BASE + u, { waitUntil: "load" });
        if (u.includes("#")) await page.evaluate(() => window.dispatchEvent(new HashChangeEvent("hashchange")));
        await page.waitForTimeout(150);
        const res = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "best-practice"]).analyze();
        const v = res.violations.map((x) => ({ id: x.id, impact: x.impact, help: x.help, nodes: x.nodes.slice(0, 3).map((n) => n.target.join(" ")), count: x.nodes.length }));
        total += v.length;
        report.push({ scheme, width, url: u, violations: v });
        console.log(`${scheme} ${width} ${u}: ${v.length ? v.map((x) => `${x.id}(${x.count})`).join(", ") : "ok"}`);
      }
      await ctx.close();
    }
  }
}
await browser.close();
fs.writeFileSync(OUT, JSON.stringify(report, null, 2));
console.log(total ? `${total} violation groups — see ${OUT}` : "no axe violations");
