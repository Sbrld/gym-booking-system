// Design-review screenshots of every page and key state.
// Usage: node scripts/screens.mjs <outDir> [baseUrl]
//   e.g. node scripts/screens.mjs design-review/before http://127.0.0.1:8010
// Run it against a server that uses a throwaway, seeded database (see design-review/PROGRESS.md),
// never against real data: a few states (forgot password, tests page) write demo rows.
import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";

const OUT = process.argv[2] || "design-review/shots";
const BASE = (process.argv[3] || "http://127.0.0.1:8010").replace(/\/$/, "");
const WIDTHS = [1440, 768, 390];
const ONLY = process.env.ONLY ? new RegExp(process.env.ONLY) : null;
const MAX_H = 12000;
const SCHEMES = (process.env.SCHEMES || "light").split(",");
fs.mkdirSync(OUT, { recursive: true });

const MEMBER = { email: "adil@kbtu.kz", password: "1234" };
const ADMIN = { email: "aldair@kbtu.kz", password: "1234" };
const BOOKER = { email: "iskander@kbtu.kz", password: "1234" };   // member with bookings and payments
const EXPIRED = { email: "expired@kbtu.kz", password: "1234" };  // membership expired

async function login(page, who) {
  await page.goto(`${BASE}/login`);
  await page.fill('input[name="email"]', who.email);
  await page.fill('input[name="password"]', who.password);
  await Promise.all([page.waitForNavigation(), page.locator('form[action="/login"] button[type="submit"]').first().click()]);
}

// name -> { role, run(page) }  (run navigates and prepares the state)
const SHOTS = [
  { name: "login", role: null, run: (p) => p.goto(`${BASE}/login`) },
  { name: "login-error", role: null, run: async (p) => {
      await p.goto(`${BASE}/login`);
      await p.fill('input[name="email"]', "nobody@example.com");
      await p.fill('input[name="password"]', "wrong");
      await Promise.all([p.waitForNavigation(), p.locator('form[action="/login"] button[type="submit"]').first().click()]);
  } },
  { name: "register", role: null, run: (p) => p.goto(`${BASE}/register`) },
  { name: "register-error", role: null, run: async (p) => {
      await p.goto(`${BASE}/register`);
      await p.fill('input[name="name"]', "Design Review");
      await p.fill('input[name="email"]', "adil@kbtu.kz");
      await p.fill('input[name="password"]', "abc");
      await Promise.all([p.waitForNavigation(), p.locator('form[action="/register"] button[type="submit"]').first().click()]);
  } },
  { name: "forgot", role: null, run: (p) => p.goto(`${BASE}/forgot-password`) },
  { name: "forgot-link", role: null, run: async (p) => {
      await p.goto(`${BASE}/forgot-password`);
      await p.fill('input[name="email"]', "iskander@kbtu.kz");
      await Promise.all([p.waitForNavigation(), p.locator('form[action="/forgot-password"] button[type="submit"]').first().click()]);
  } },
  { name: "reset-valid", role: null, run: async (p) => {
      await p.goto(`${BASE}/forgot-password`);
      await p.fill('input[name="email"]', "iskander@kbtu.kz");
      await Promise.all([p.waitForNavigation(), p.locator('form[action="/forgot-password"] button[type="submit"]').first().click()]);
      const href = await p.locator('a[href*="/reset-password/"]').first().getAttribute("href");
      await p.goto(href.startsWith("http") ? href : BASE + href);
  } },
  { name: "reset-invalid", role: null, run: (p) => p.goto(`${BASE}/reset-password/not-a-real-token`) },
  // the branded 404 only renders with DEBUG off: set PROD_BASE to a DJANGO_DEBUG=0 server
  { name: "not-found", role: null, run: (p) => p.goto(`${process.env.PROD_BASE || BASE}/this-page-does-not-exist`) },

  { name: "home", role: MEMBER, run: (p) => p.goto(`${BASE}/`) },
  { name: "home-search-empty", role: MEMBER, run: (p) => p.goto(`${BASE}/?q=zzzz-nothing&upcoming=1`) },
  { name: "home-all", role: MEMBER, run: (p) => p.goto(`${BASE}/?q=&upcoming=0`) },
  { name: "home-flash-error", role: MEMBER, run: (p) => p.goto(`${BASE}/admin`) },  // "Access denied" redirect
  { name: "home-menu-open", role: MEMBER, widths: [390], run: async (p) => {
      await p.goto(`${BASE}/`);
      const t = p.locator("[data-nav-toggle]");
      if (await t.count()) { await t.first().click(); await p.waitForTimeout(400); }
  } },
  { name: "home-focus", role: MEMBER, widths: [1440], full: false, run: async (p) => {
      await p.goto(`${BASE}/`);
      for (let i = 0; i < 4; i++) await p.keyboard.press("Tab");
  } },

  { name: "home-bookings", role: BOOKER, run: (p) => p.goto(`${BASE}/#bookings`) },
  // weekly calendar and the bookings list (with the full-refund deadline), viewport-sized
  { name: "home-calendar", role: BOOKER, widths: [1440, 390], full: false, run: (p) => p.goto(`${BASE}/#calendar`) },
  { name: "home-calendar-next", role: BOOKER, widths: [1440, 390], full: false, run: (p) => p.goto(`${BASE}/?week=1#calendar`) },
  { name: "home-bookings-list", role: BOOKER, widths: [1440, 390], full: false, run: (p) => p.goto(`${BASE}/#bookings`) },
  { name: "home-expired", role: EXPIRED, run: (p) => p.goto(`${BASE}/`) },
  { name: "admin", role: ADMIN, run: (p) => p.goto(`${BASE}/admin`) },
  { name: "admin-trainings", role: ADMIN, run: (p) => p.goto(`${BASE}/admin#trainings`) },
  { name: "admin-trainings-edit", role: ADMIN, widths: [1440], full: false, run: async (p) => {
      await p.goto(`${BASE}/admin#trainings`);
      const row = p.locator("#t-trainings tbody tr[data-row]").nth(1);
      await row.locator('input[name="capacity"]').fill("40");
      await row.locator('input[name="title"]').focus();
      await p.locator("#f-trainings").fill("yoga");
      await row.locator('input[name="title"]').hover();
  } },
  { name: "admin-members", role: ADMIN, run: (p) => p.goto(`${BASE}/admin#members`) },
  { name: "admin-bookings", role: ADMIN, run: (p) => p.goto(`${BASE}/admin#bookings`) },
  { name: "admin-payments", role: ADMIN, run: (p) => p.goto(`${BASE}/admin#payments`) },
  { name: "admin-menu-open", role: ADMIN, widths: [390], full: false, run: async (p) => {
      await p.goto(`${BASE}/stats`);
      await p.evaluate(() => window.scrollTo(0, 0));
      await p.locator("[data-nav-toggle]").click();
      await p.waitForTimeout(400);
  } },
  { name: "stats", role: ADMIN, run: (p) => p.goto(`${BASE}/stats`) },
  { name: "audit", role: ADMIN, run: (p) => p.goto(`${BASE}/admin/audit`) },
  { name: "audit-empty", role: ADMIN, run: (p) => p.goto(`${BASE}/admin/audit?q=zzzz-nothing`) },
  { name: "tests", role: ADMIN, run: (p) => p.goto(`${BASE}/tests`, { timeout: 300000 }) },
];

let testsHtml = null;  // /tests runs the whole suite: fetch once, replay for other viewports

const browser = await chromium.launch();
const consoleIssues = [];
try {
  for (const scheme of SCHEMES) {
    for (const width of WIDTHS) {
      for (const role of [null, MEMBER, BOOKER, EXPIRED, ADMIN]) {
        const shots = SHOTS.filter((s) => s.role === role && (!s.widths || s.widths.includes(width)) && (!ONLY || ONLY.test(s.name)));
        if (!shots.length) continue;
        const ctx = await browser.newContext({ viewport: { width, height: 900 }, colorScheme: scheme, reducedMotion: "reduce" });
        const page = await ctx.newPage();
        page.on("console", (m) => {
          // the 404 page's own document status is expected, not a bug
          if (/this-page-does-not-exist/.test(page.url()) && /status of 404/.test(m.text())) return;
          if (["error", "warning"].includes(m.type())) consoleIssues.push(`${width} ${page.url()}: ${m.type()} ${m.text()}`); });
        page.on("pageerror", (e) => consoleIssues.push(`${width} ${page.url()}: pageerror ${e.message}`));
        if (role) await login(page, role);
        for (const s of shots) {
          if (s.name === "tests") {
            if (testsHtml) {
              await page.route(`${BASE}/tests`, (r) => r.fulfill({ status: 200, contentType: "text/html; charset=utf-8", body: testsHtml }));
            }
          }
          await s.run(page);
          if (s.name === "tests" && !testsHtml) testsHtml = await page.content();
          await page.waitForLoadState("networkidle").catch(() => {});
          await page.evaluate(() => document.fonts && document.fonts.ready);
          if (s.full !== false) await page.evaluate(() => window.scrollTo(0, 0));
          const suffix = scheme === "light" ? "" : `-${scheme}`;
          // JPEG keeps the review folder small; very tall pages are cut at MAX_H (noted in the report)
          const file = path.join(OUT, `${s.name}-${width}${suffix}.jpg`);
          const full = s.full !== false;
          const h = full ? await page.evaluate(() => document.documentElement.scrollHeight) : 900;
          const clip = full && h > MAX_H ? { x: 0, y: 0, width, height: MAX_H } : undefined;
          await page.screenshot({ path: file, fullPage: full, type: "jpeg", quality: 78, clip });
          console.log("saved", file);
          if (s.name === "tests") await page.unroute(`${BASE}/tests`).catch(() => {});
        }
        await ctx.close();
      }
    }
  }
} finally {
  await browser.close();
}
fs.writeFileSync(path.join(OUT, "console.txt"), consoleIssues.join("\n") || "no console errors or warnings\n");
console.log(consoleIssues.length ? `console issues: ${consoleIssues.length}` : "console clean");
