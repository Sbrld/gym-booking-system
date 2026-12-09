// Builds design-review/compare.html: before and after screenshots side by side for every page and state.
// Usage: node scripts/compare.mjs
import fs from "node:fs";

const DIR = "design-review";
const before = new Set(fs.readdirSync(`${DIR}/before`));
const after = fs.readdirSync(`${DIR}/after`).filter((f) => f.endsWith(".jpg"));

const LABELS = {
  "login": "Log in", "login-error": "Log in — wrong password", "register": "Create account", "register-error": "Create account — weak password",
  "forgot": "Forgot password", "forgot-link": "Forgot password — demo reset link", "reset-valid": "Reset password", "reset-invalid": "Reset password — invalid link",
  "not-found": "404", "home": "Member — timetable", "home-search-empty": "Member — search with no results", "home-all": "Member — all trainings incl. past",
  "home-flash-error": "Member — error message (access denied)", "home-menu-open": "Member — mobile menu", "home-focus": "Member — keyboard focus",
  "home-bookings": "Member — with bookings and payments", "home-expired": "Member — expired membership",
  "admin": "Admin — overview", "admin-trainings": "Admin — trainings", "admin-trainings-edit": "Admin — editing a row (filter + unsaved)",
  "admin-members": "Admin — members", "admin-bookings": "Admin — all bookings", "admin-payments": "Admin — payments", "admin-menu-open": "Admin — mobile menu",
  "stats": "Statistics", "audit": "Audit log", "audit-empty": "Audit log — no matches", "tests": "Tests",
};
// states that did not exist as separate screens before: compare with the page they came from
const FALLBACK = {
  "admin-trainings": "admin", "admin-trainings-edit": "admin", "admin-members": "admin", "admin-bookings": "admin", "admin-payments": "admin",
  "admin-menu-open": "home-menu-open", "home-bookings": "home", "home-expired": "home",
};
const ORDER = Object.keys(LABELS);

const shots = {};
for (const f of after) {
  const m = f.match(/^(.+)-(\d+)(-dark)?\.jpg$/);
  if (!m) continue;
  const [, name, w, dark] = m;
  shots[name] ??= {};
  shots[name][`${w}${dark ? "-dark" : ""}`] = f;
}
const names = Object.keys(shots).sort((a, b) => (ORDER.indexOf(a) + 1 || 99) - (ORDER.indexOf(b) + 1 || 99));

const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;");
let sections = "";
for (const name of names) {
  const variants = Object.keys(shots[name]).sort((a, b) => parseInt(b) - parseInt(a) || a.localeCompare(b));
  const panes = variants.map((v, i) => {
    const w = parseInt(v);
    const dark = v.endsWith("dark");
    let b = `${name}-${w}.jpg`, note = "";
    if (!before.has(b) && FALLBACK[name] && before.has(`${FALLBACK[name]}-${w}.jpg`)) { b = `${FALLBACK[name]}-${w}.jpg`; note = `before: this state was part of “${LABELS[FALLBACK[name]] || FALLBACK[name]}”`; }
    const hasBefore = before.has(b) && !dark;
    const left = hasBefore
      ? `<a href="before/${b}" target="_blank"><img loading="lazy" src="before/${b}" alt="Before: ${esc(LABELS[name] || name)}, ${w}px"></a>`
      : `<div class="none">${dark ? "No dark theme before" : "No separate screen before"}</div>`;
    return `<div class="pane" data-variant="${v}"${i ? " hidden" : ""}>
      <figure><figcaption>Before${note ? ` <span>${esc(note)}</span>` : ""}</figcaption>${left}</figure>
      <figure><figcaption>After</figcaption><a href="after/${shots[name][v]}" target="_blank"><img loading="lazy" src="after/${shots[name][v]}" alt="After: ${esc(LABELS[name] || name)}, ${w}px${dark ? ", dark" : ""}"></a></figure>
    </div>`;
  }).join("");
  const tabs = variants.map((v, i) => `<button type="button" aria-pressed="${i === 0}" data-show="${v}">${v.replace("-dark", " · dark")}</button>`).join("");
  sections += `<section id="${name}"><header><h2>${esc(LABELS[name] || name)}</h2><div class="seg" role="group" aria-label="Width">${tabs}</div></header>${panes}</section>\n`;
}

const html = `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Before / after · Gym Booking System redesign</title>
<style>
@font-face{font-family:A;src:url("../gym/static/gym/fonts/archivo-var-latin.woff2") format("woff2");font-weight:100 900;font-stretch:62% 125%;font-display:swap}
:root{--bg:#fbfbfa;--line:#dfdfdb;--t2:#484844;--t3:#62625d;--ink:#121211;--volt:#d4f53c}
*{box-sizing:border-box}body{margin:0;font-family:A,system-ui,sans-serif;background:var(--bg);color:var(--ink);font-variant-numeric:tabular-nums}
.top{position:sticky;top:0;z-index:2;background:rgb(251 251 250/.92);backdrop-filter:blur(8px);border-bottom:1px solid var(--line)}
.top div{max-width:1600px;margin:0 auto;padding:14px 24px;display:flex;gap:16px;align-items:center;flex-wrap:wrap}
.top b{font-stretch:116%;font-weight:800}.top .tag{background:var(--volt);padding:2px 8px;border-radius:4px;font-weight:700;font-size:13px}
.top nav{display:flex;gap:4px;flex-wrap:nowrap;overflow-x:auto;font-size:13px;flex:1;min-width:0;scrollbar-width:thin}.top nav a{white-space:nowrap}.top nav a{color:var(--t2);text-decoration:none;padding:4px 8px;border-radius:999px;border:1px solid var(--line)}
.top nav a:hover{border-color:var(--ink)}
main{max-width:1600px;margin:0 auto;padding:32px 24px 80px}
h1{font-size:44px;font-stretch:116%;letter-spacing:-.025em;margin:0 0 8px}main>p{color:var(--t2);max-width:70ch;margin:0 0 40px}
section{scroll-margin-top:72px;margin:0 0 56px;padding-top:24px;border-top:1px solid var(--line)}
section header{display:flex;justify-content:space-between;align-items:center;gap:16px;flex-wrap:wrap;margin-bottom:16px}
h2{margin:0;font-size:22px;font-stretch:108%}
.seg{display:flex;gap:2px;background:#f4f4f2;padding:3px;border-radius:8px}
.seg button{font:inherit;font-size:13px;font-weight:600;border:0;background:none;padding:6px 10px;border-radius:6px;color:var(--t3);cursor:pointer}
.seg button[aria-pressed=true]{background:#fff;color:var(--ink);box-shadow:0 0 0 1px var(--line)}
.pane{display:grid;grid-template-columns:1fr 1fr;gap:24px;align-items:start}
figure{margin:0}figcaption{font-size:13px;font-weight:700;margin-bottom:8px}figcaption span{font-weight:400;color:var(--t3)}
img{display:block;width:100%;height:auto;border:1px solid var(--line);border-radius:8px;background:#fff}
.pane[data-variant^="390"] img,.pane[data-variant^="768"] img{max-width:420px}
.none{height:200px;display:grid;place-items:center;border:1px dashed var(--line);border-radius:8px;color:var(--t3);font-size:14px}
[hidden]{display:none!important}
@media (max-width:800px){.pane{grid-template-columns:1fr}}
</style></head><body>
<div class="top"><div><b>Gym Booking System</b><span class="tag">Before / after</span>
<nav aria-label="Pages">${names.map((n) => `<a href="#${n}">${esc(LABELS[n] || n)}</a>`).join("")}</nav></div></div>
<main>
<h1>Redesign: before and after</h1>
<p>Every page and key state at 1440, 768 and 390 px, plus the new dark theme. Screenshots are cut at 12,000 px; the old admin page was 105,770 px tall.
Click a picture to open it full size. Notes: <a href="AUDIT.md">AUDIT.md</a>, <a href="DIRECTION.md">DIRECTION.md</a>, <a href="REPORT.md">REPORT.md</a>.</p>
${sections}
</main>
<script>
document.addEventListener("click", function (e) {
  var b = e.target.closest("[data-show]"); if (!b) return;
  var s = b.closest("section");
  s.querySelectorAll("[data-show]").forEach(function (x) { x.setAttribute("aria-pressed", String(x === b)); });
  s.querySelectorAll(".pane").forEach(function (p) { p.hidden = p.dataset.variant !== b.dataset.show; });
});
</script>
</body></html>`;
fs.writeFileSync(`${DIR}/compare.html`, html);
console.log(`compare.html: ${names.length} pages/states`);
