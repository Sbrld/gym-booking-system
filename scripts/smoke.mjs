// End-to-end smoke test of the UI flows in a real browser.
// Usage: node scripts/smoke.mjs [baseUrl]     (writes to the throwaway design DB only)
import { chromium } from "playwright";

const BASE = (process.argv[2] || "http://127.0.0.1:8010").replace(/\/$/, "");
const results = [];
const check = (name, ok, extra = "") => { results.push({ name, ok }); console.log(`${ok ? "PASS" : "FAIL"}  ${name}${extra ? "  " + extra : ""}`); };
const errors = [];

async function session(email, viewport = { width: 1280, height: 900 }) {
  const ctx = await browser.newContext({ viewport });
  const page = await ctx.newPage();
  page.on("pageerror", (e) => errors.push(`${page.url()}: ${e.message}`));
  page.on("console", (m) => { if (m.type() === "error") errors.push(`${page.url()}: ${m.text()}`); });
  if (email) {
    await page.goto(`${BASE}/login`);
    await page.fill("#email", email);
    await page.fill("#pw", "1234");
    await Promise.all([page.waitForNavigation(), page.click('form[action="/login"] button[type="submit"]')]);
  }
  return { ctx, page };
}
const flash = (page) => page.locator(".alert-body").first().textContent().catch(() => "");

const browser = await chromium.launch();
try {
  // ---------- anonymous ----------
  {
    const { ctx, page } = await session(null);
    await page.goto(`${BASE}/login`);
    await page.fill("#pw", "secret1");
    await page.click("[data-toggle-password]");
    check("password reveal toggles type", (await page.getAttribute("#pw", "type")) === "text");
    await page.fill("#email", "nobody@example.com");
    await Promise.all([page.waitForNavigation(), page.click('button[type="submit"]')]);
    check("wrong login shows error beside form", /Wrong email or password/.test(await flash(page)));
    await page.click("[data-dismiss]");
    check("message can be dismissed", (await page.locator(".alert").count()) === 0);
    await page.goto(`${BASE}/register`);
    await page.fill("#pw", "abc");
    const met = await page.locator(".pw-rules li.is-met").count();
    await page.fill("#pw", "abcdefg1");
    const met2 = await page.locator(".pw-rules li.is-met").count();
    check("password checklist reacts", met === 1 && met2 === 3, `${met}->${met2}`);
    const email = `ui-smoke-${Date.now()}@example.com`;
    await page.fill("#name", "UI Smoke");
    await page.fill("#email", email);
    await Promise.all([page.waitForNavigation(), page.click('button[type="submit"]')]);
    check("registration works", /Account created/.test(await flash(page)));
    await page.goto(`${BASE}/forgot-password`);
    await page.fill("#email", email);
    await Promise.all([page.waitForNavigation(), page.click('button[type="submit"]')]);
    const href = await page.getAttribute('a[href*="/reset-password/"]', "href");
    await page.goto(href);
    await page.fill("#pw", "newpass123");
    await Promise.all([page.waitForNavigation(), page.click('button[type="submit"]')]);
    check("password reset works", /Password updated/.test(await flash(page)));
    await ctx.close();
  }

  // ---------- member ----------
  {
    const { ctx, page } = await session("zhanibek@kbtu.kz");
    page.on("dialog", (d) => d.accept());
    const before = await page.locator(".slot.is-booked").count();
    const btn = page.locator("button.btn-book[name=session_id]").first();
    const title = (await btn.getAttribute("aria-label")).split(",")[0].replace("Book ", "");
    await Promise.all([page.waitForNavigation(), btn.click()]);
    check("booking works", /Booked:/.test(await flash(page)), title);
    check("booked row is marked", (await page.locator(".slot.is-booked").count()) === before + 1);
    await page.click('[data-amount="20"]');
    check("amount chip fills input", (await page.inputValue("#topup-amt")) === "20");
    await Promise.all([page.waitForNavigation(), page.click('#wallet button[type="submit"]')]);
    check("top-up works", /topped up by \$20.00/.test(await flash(page)));
    await Promise.all([page.waitForNavigation(), page.locator(".booking button.btn-danger").first().click()]);
    check("cancel with confirm works", /Cancelled:/.test(await flash(page)));
    await page.goto(`${BASE}/?q=zzzz-none&upcoming=1`);
    check("empty search state", (await page.locator(".empty-title").first().textContent()).includes("No trainings match"));
    await ctx.close();
  }
  // ---------- weekly calendar, booking rules and refund deadline (PR #6) ----------
  {
    const { ctx, page } = await session("adil@kbtu.kz");
    const range = () => page.locator(".cal-range").textContent();
    check("calendar: 7 days, Monday first", (await page.locator(".cal-day").count()) === 7
      && (await page.locator(".cal-dow").first().textContent()) === "Mon");
    check("calendar: today is marked", (await page.locator(".cal-day.is-today .badge", { hasText: "Today" }).count()) === 1);
    const r0 = await range();
    await Promise.all([page.waitForNavigation(), page.locator(".cal-nav").getByRole("link", { name: "Next week" }).click()]);
    check("calendar: next week", /[?&]week=1\b/.test(page.url()) && (await range()) !== r0 && (await page.locator(".cal-day.is-today").count()) === 0, await range());
    await Promise.all([page.waitForNavigation(), page.locator(".cal-nav").getByRole("link", { name: "Today (this week)" }).click()]);
    check("calendar: back to this week", (await range()) === r0);
    await page.goto(`${BASE}/?q=yoga&upcoming=1`);
    await Promise.all([page.waitForNavigation(), page.locator(".cal-nav").getByRole("link", { name: "Next week" }).click()]);
    const u = new URL(page.url());
    check("calendar: week links keep the search", u.searchParams.get("q") === "yoga" && u.searchParams.get("week") === "1", page.url());
    await page.goto(`${BASE}/`);

    // two free trainings at the same moment -> book one from the calendar, the other is refused
    const pair = await page.evaluate(() => {
      const mine = new Set([...document.querySelectorAll(".cal-slot.mine time")].map((t) => t.dateTime));
      const by = {};
      document.querySelectorAll(".cal-slot:not(.mine)").forEach((li) => {
        const b = li.querySelector("button.btn-book[name=session_id]");
        const t = li.querySelector("time").dateTime;
        if (b && !mine.has(t)) (by[t] = by[t] || []).push(b.value);
      });
      return Object.values(by).find((ids) => ids.length >= 2) || null;
    });
    if (!pair) check("calendar: found two trainings at the same time", false, "none left in this week's data");
    else {
      const minesBefore = await page.locator(".cal-slot.mine").count();
      await Promise.all([page.waitForNavigation(), page.click(`.cal-grid button[name=session_id][value="${pair[0]}"]`)]);
      check("calendar: booking from the calendar works", /Booked:/.test(await flash(page)), await flash(page));
      check("calendar: booked training is marked in calendar and list",
        (await page.locator(".cal-slot.mine").count()) === minesBefore + 1 && (await page.locator(".slot.is-booked").count()) >= 1);
      await page.waitForTimeout(6500);
      check("success message hides itself after 6 s", (await page.locator(".alert.ok").count()) === 0);
      await Promise.all([page.waitForNavigation(), page.click(`.slots button[name=session_id][value="${pair[1]}"]`)]);
      const msg = await flash(page);
      check("rule: time conflict is refused", /Time conflict/.test(msg) && (await page.locator(".alert.err").count()) === 1, msg);
      await page.waitForTimeout(6500);
      check("error message stays until closed", (await page.locator(".alert.err").count()) === 1);
    }

    // refund deadline = start - LATE_CANCEL_HOURS, and the confirm text matches the refund
    const hours = Number((await page.locator(".lede strong").textContent()).match(/\d+/)[0]);
    const rows = await page.locator(".booking:not(.is-past)").evaluateAll((els) => els.map((li) => ({
      meta: li.querySelector(".booking-meta").textContent.replace(/\s+/g, " "),
      until: li.querySelector(".refund-until .num")?.textContent,
      passed: !!li.querySelector(".refund-until.is-passed"),
      late: !!li.querySelector(".badge.amber"),
      confirm: li.querySelector("[data-confirm]")?.dataset.confirm || "",
    })));
    check("bookings: every upcoming booking shows 'Full refund until'", rows.length > 0 && rows.every((r) => r.until), `${rows.length} rows`);
    const okDeadline = rows.every((r) => {
      const m = r.meta.match(/(\w{3}) (\d+) (\w{3}), (\d\d):(\d\d)/);           // "Thu 10 Dec, 10:00"
      const d = r.until.match(/(\w{3}) (\d+) (\w{3}), (\d\d):(\d\d)/);
      const start = new Date(`${m[2]} ${m[3]} 2000 ${m[4]}:${m[5]}`), end = new Date(`${d[2]} ${d[3]} 2000 ${d[4]}:${d[5]}`);
      return Math.round((start - end) / 36e5) === hours;
    });
    check(`bookings: deadline is ${hours} h before the start`, okDeadline, JSON.stringify(rows.map((r) => [r.meta, r.until])));
    check("bookings: late flag, 'passed' and confirm text agree", rows.every((r) => r.late === r.passed
      && (r.late ? /Late cancellation.*50% of \$\d+\.\d\d/.test(r.confirm) : /You get the full \$\d+\.\d\d back/.test(r.confirm))),
      JSON.stringify(rows.map((r) => [r.late, r.passed, r.confirm])));
    let asked = "";
    page.once("dialog", (d) => { asked = d.message(); d.dismiss(); });
    await page.locator(".booking:not(.is-past) button.btn-danger").first().click();
    await page.waitForTimeout(200);
    check("cancel: confirm shows the refund, dismiss keeps the booking", /refunded|back\./.test(asked) && new URL(page.url()).pathname === "/", asked);
    await ctx.close();
  }
  {
    const { ctx, page } = await session("expired@kbtu.kz");
    check("calendar: expired member cannot book", (await page.locator(".cal-grid button.btn-book:not([disabled])").count()) === 0
      && (await page.locator(".cal-grid button.btn-book[disabled]").count()) > 0);
    await ctx.close();
  }
  {
    const { ctx, page } = await session("zhanibek@kbtu.kz", { width: 390, height: 844 });
    await page.click("[data-nav-toggle]");
    check("mobile menu opens", (await page.getAttribute("[data-nav-toggle]", "aria-expanded")) === "true" && await page.locator("#site-nav").isVisible());
    await page.keyboard.press("Escape");
    await page.waitForTimeout(300);
    check("mobile menu closes on Escape", (await page.getAttribute("[data-nav-toggle]", "aria-expanded")) === "false");
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    check("no horizontal scroll at 390px", overflow <= 0, `overflow ${overflow}px`);
    await ctx.close();
  }

  // ---------- admin ----------
  {
    const { ctx, page } = await session("aldair@kbtu.kz");
    await page.goto(`${BASE}/admin`);
    check("admin: only overview visible", await page.locator("#overview").isVisible() && !(await page.locator("#bookings").isVisible()));
    await page.click('[data-tabs] a[href="#bookings"]');
    check("admin: bookings tab shows", await page.locator("#bookings").isVisible() && page.url().endsWith("#bookings"));
    const visible = await page.locator("#t-bookings tbody tr[data-row]:visible").count();
    check("admin: bookings paged to 50", visible === 50, `${visible}`);
    await page.click("#m-bookings");
    check("admin: show more adds rows", (await page.locator("#t-bookings tbody tr[data-row]:visible").count()) === 100);
    const who = (await page.locator("#t-bookings tbody tr[data-row] td.cell-main").first().textContent()).trim();
    await page.fill("#f-bookings", "zzzz-none");
    check("admin: filter empty state", await page.locator("#t-bookings tr[data-empty]").isVisible());
    await page.fill("#f-bookings", "");
    let msg = "";
    page.once("dialog", (d) => { msg = d.message(); d.dismiss(); });
    await page.locator("#t-bookings tbody tr[data-row] button").first().click();
    await page.waitForTimeout(200);
    check("admin: cancel asks with row details", msg.includes("booking for") && !msg.includes("{"), msg);
    check("admin: dismissing confirm keeps page", page.url().includes("/admin"));

    await page.click('[data-tabs] a[href="#trainings"]');
    const row = page.locator("#t-trainings tbody tr[data-row]").first();
    const cap = row.locator('input[name="capacity"]');
    const old = await cap.inputValue();
    await cap.fill(String(Number(old) + 1));
    check("admin: edited row is marked", await row.evaluate((r) => r.classList.contains("is-dirty")));
    await Promise.all([page.waitForNavigation(), row.locator(".btn-save").click()]);
    check("admin: save training works", /updated|changed|saved/i.test(await flash(page)), await flash(page));
    await page.goto(`${BASE}/admin#trainings`);
    const row2 = page.locator("#t-trainings tbody tr[data-row]").first();
    await row2.locator('input[name="capacity"]').fill(old);
    await Promise.all([page.waitForNavigation(), row2.locator(".btn-save").click()]);
    let dmsg = "";
    await page.goto(`${BASE}/admin#trainings`);
    page.once("dialog", (d) => { dmsg = d.message(); d.dismiss(); });
    await page.locator("#t-trainings .btn-delete").first().click();
    await page.waitForTimeout(200);
    check("admin: delete asks with training name", /^Delete .+ on \d{4}-\d\d-\d\d at \d\d:\d\d\?/.test(dmsg), dmsg);

    await page.goto(`${BASE}/admin#trainings`);
    await page.fill("#c-title", "Smoke Test Class");
    await page.fill("#c-trainer", "Robot");
    await page.fill("#c-date", "2030-01-15");
    await page.fill("#c-time", "07:30");
    await Promise.all([page.waitForNavigation(), page.click('#trainings-create button[type="submit"]')]);
    check("admin: create training works", /Training created: Smoke Test Class/.test(await flash(page)));
    await page.goto(`${BASE}/admin#trainings`);
    await page.fill("#f-trainings", "Smoke Test Class");
    page.once("dialog", (d) => d.accept());
    await Promise.all([page.waitForNavigation(), page.locator("#t-trainings tbody tr[data-row]:visible .btn-delete").first().click()]);
    check("admin: delete training works", /deleted/i.test(await flash(page)), await flash(page));

    await page.goto(`${BASE}/admin#members`);
    const zrow = page.locator("#t-members tbody tr", { hasText: "zhanibek@kbtu.kz" });
    page.once("dialog", (d) => d.accept());
    await Promise.all([page.waitForNavigation(), zrow.getByRole("button", { name: "Expire" }).click()]);
    check("admin: expire member works", /expired/.test(await flash(page)));
    await page.goto(`${BASE}/admin#members`);
    await Promise.all([page.waitForNavigation(), page.locator("#t-members tbody tr", { hasText: "zhanibek@kbtu.kz" }).getByRole("button", { name: "Activate" }).click()]);
    check("admin: activate member works", /active/.test(await flash(page)));

    await page.goto(`${BASE}/admin/audit?type=session`);
    check("audit: type chip is current", (await page.locator('.kind-chip[aria-current="true"]').textContent()).includes("Trainings"));
    const resp = await page.request.get(`${BASE}/admin/export/bookings.csv`);
    check("csv export still served", resp.status() === 200 && resp.headers()["content-type"].startsWith("text/csv"));
    await ctx.close();
  }
} finally {
  await browser.close();
}
check("no JS errors", errors.length === 0, errors.join(" | "));
const failed = results.filter((r) => !r.ok).length;
console.log(`\n${results.length - failed}/${results.length} checks passed`);
process.exit(failed ? 1 : 0);
