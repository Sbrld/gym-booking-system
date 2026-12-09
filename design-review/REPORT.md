# Frontend redesign: report

Branch `frontend-redesign`. Screenshots (`before/`, `after/`, light and dark) and the side-by-side page `compare.html`
are kept out of `main` (~43 MB); they live on the branch [`design-review-assets`](https://github.com/Sbrld/gym-booking-system/tree/design-review-assets/design-review).
Background: [`AUDIT.md`](AUDIT.md) (problems before), [`DIRECTION.md`](DIRECTION.md) (visual direction),
[`PROGRESS.md`](PROGRESS.md) (decision log).

## In one paragraph
The site went from an unstyled Bootstrap-like admin kit to one consistent system: graphite neutrals, one volt-yellow accent,
Archivo wide headings, tabular numbers, hairlines instead of shadowed cards, and a dark theme. The member page is now a
**timetable grouped by day** where every row shows its state before you click (book / few left / full / booked / ended /
top up), with the wallet and club occupancy beside it. The **admin page went from 105,770 px tall to one screen per tab**,
with filters, paging, unsaved-row highlighting and confirmations for every destructive action. No backend file was changed:
views, services, URLs, models, settings and tests are as before, and all 88 tests pass.

## Scores, before → after (1–10)

Criteria as in the audit: hierarchy · typography · spacing/rhythm · colour/contrast · consistency · polish · responsive · states · accessibility · speed.

| Page | Before | After | Why the after score |
|---|---|---|---|
| Global shell | 3 3 4 4 4 2 3 3 3 7 | **9 9 8 9 9 8 9 8 9 9** | Landmarks, skip link, sticky header with the balance always visible, mobile menu (Esc/outside click), dismissible messages with `role=alert/status`, footer with the time zone. |
| Log in / register / reset | 3 3 3 5 5 2 5 4 5 9 | **9 9 9 9 9 9 9 9 9 9** | Split layout with a "how it works" panel; errors next to the form; live password-rule checklist; show/hide; correct `autocomplete`; demo reset link with Copy / Open. |
| Member timetable `/` | 3 3 3 4 4 3 2 3 4 6 | **9 9 8 9 9 8 9 9 9 9** | Grouped by day with sticky day headers and "Today"; state per row instead of an error after POST; calm meters (colour only when nearly full); bookings list with date tiles and confirm-before-cancel; stacked tables on phones. |
| Admin `/admin` | 2 3 3 3 4 2 1 3 3 2 | **8 8 8 9 9 8 8 8 9 5** | Tabs synced to the URL; filter and "show more" on every long table; inline editing that looks like text until hovered; edited rows marked; labelled "Create training" form. **Speed stays at 5**: the view still sends all 2,059 bookings (see limits). |
| Stats | 4 4 5 4 5 4 5 5 5 9 | **9 9 8 9 9 8 9 8 9 9** | Figures strip instead of four cards; ranked list with ink bars; trainer bar chart; number grouping (2,059). |
| Audit log | 5 4 5 5 5 4 4 5 4 9 | **8 8 8 9 9 8 8 9 9 9** | Type chips that are filter links with counts; labelled filters; Reset only when filtered; stacked rows on phones. |
| Tests | 4 3 4 5 5 3 3 4 5 6 | **8 8 8 9 9 8 8 8 9 6** | Status block with a pass ratio bar, collapsible groups (failed groups open), mono names that wrap at `.`/`_`; a progress notice when you open the page. Speed is the test run itself (~40 s). |
| 404 / 500 | Django default | **9** | Branded 404 with the next step; standalone 500 that needs no context. |

## Lighthouse (mobile preset, simulated 4G, local `runserver` with `DEBUG=0`)

| Page | Perf | A11y | Best pr. | SEO | LCP | TBT | CLS | DOM |
|---|---|---|---|---|---|---|---|---|
| `/login` before → after | 100 → 100 | 91 → **100** | 96 → **100** | 90 → **100** | 0.8 → 1.8 s | 0 → 0 ms | 0 → 0 | 24 → 106 |
| `/` (member) | 100 → 98 | 83 → **100** | 96 → **100** | 90 → **100** | 0.9 → 2.3 s | 0 → 60 ms | 0 → 0 | 927 → 1,008 |
| `/admin` | 37 → **46** | 83 → **100** | 96 → **100** | 90 → **100** | 7.8 → 6.9 s | 950 → 600 ms | 0 → 0 | 31,926 → **22,739** |
| `/stats` | 100 → 99 | 89 → **100** | 96 → **100** | 90 → **100** | 0.8 → 2.0 s | 0 → 0 ms | 0 → 0 | 204 → 338 |

Raw data: `lighthouse-before.json`, `lighthouse-after.json`. The baseline `/admin` was measured twice; the second run
timed out (score 0), so the first run is reported.
**After merging PR #6** (weekly calendar on the member page; same setup, `lighthouse-merge.json`):

| Page | Perf | A11y | Best pr. | SEO | LCP | TBT | CLS | DOM |
|---|---|---|---|---|---|---|---|---|
| `/login` | 100 | 100 | 100 | 100 | 1.7 s | 0 ms | 0 | 106 |
| `/` (member, with calendar) | 98 | 100 | 100 | 100 | 2.3 s | 70 ms | 0 | 1,444 |
| `/admin` | 43 | 100 | 100 | 100 | 6.6 s | 810 ms | 0 | 22,801 |
| `/stats` | 100 | 100 | 100 | 100 | 1.8 s | 0 ms | 0 | 343 |

LCP is higher on light pages because the old site had no web font and no stylesheet at all (8 KB pages); the new pages
load one 90 KB variable font (preloaded, `font-display: swap`, metric-matched fallback, so CLS stays 0).

**axe-core** (WCAG 2.1 A/AA + best practice; every page and admin tab, light and dark, 1440 and 390 px):
**0 violations** (`a11y-after.json`). Before: Lighthouse flagged missing `lang`, contrast, unlabelled inputs and
data cells without headers.

## Main changes
- **Design system** in `gym/static/gym/app.css`: 13-step neutral scale, one accent, semantic success/warning/danger/info,
  type scale (12–48 px), 4 px spacing scale, 3 radii, 2 shadows, motion 120/200/320 ms with one ease-out curve,
  `prefers-reduced-motion`, `prefers-color-scheme: dark` (tokens only). No hard-coded colours in templates.
- **Fonts**: Archivo variable (weight + width axes, one 90 KB file) and IBM Plex Mono 400 (15 KB), self-hosted, OFL.
- **Templates**: all 10 pages rewritten; new partials `_icons.html` (inline SVG sprite, 20 icons), `_messages.html`,
  `_auth_aside.html`, `_payment_status.html`, `_admin_session_row.html`, plus `404.html`, `500.html`.
  `_style.html` (inline CSS) is gone.
- **JavaScript** (`gym/static/gym/app.js`, ~15 KB unminified, no libraries, progressive enhancement: every form works without it):
  mobile menu, show password, password checklist, dismiss messages, confirmations, double-submit guard, top-up amount
  chips, occupancy chart, admin tabs, table filter + paging, unsaved-row marking with a leave-page warning, copy link.
- **Admin HTML**: one shared form per table for member actions and cancellations (same POST fields as before), and the
  confirmation text is built from the row in JS. Bookings markup per row ~720 → ~350 bytes; page 1.90 MB → 1.08 MB
  (baseline 1.37 MB).
- **Meta**: `lang`, description, theme colours (light/dark), Open Graph image (`og.png`, rendered from HTML),
  SVG favicon, touch icon.
- **Copy**: concrete and from the real rules ("Cancel at least 2 hours before it starts for a full refund; after that you
  get half back", "New members start with an active membership and a $100 demo balance"). No invented numbers or quotes.

## Contracts kept (tests and CI read these)
`Tests: N / N passed` (CI regex, checked: 88/88), `Payments &amp; Revenue Overview`, `Club occupancy` on home and admin,
`&lt; 2h left: 50% refund`, `(50% late cancel)`, `partial_refund` (now in `data-status`), `All bookings` only on `/admin`,
CSV export links, `Timed out`, test group names and docs, CSRF inputs, the `/reset-password/<token>` link, message
classes `ok/err/notice`, every form's action, method and field names.

## Verification
- `python manage.py test`: **88/88 OK**; `manage.py check`: no issues; CI's `/tests` step replayed: 88/88.
- `node scripts/smoke.mjs`: **32/32** browser checks: register, wrong login, reset password, book, top up, cancel with
  confirmation, empty search, mobile menu, no horizontal scroll at 390 px, admin tabs, paging, filter, cancel/delete
  confirmations with row details, save/create/delete training, expire/activate member, audit chips, CSV download, no JS errors.
- Screenshot runs: no console errors or warnings (`after/console.txt`).

## New dependencies
| Package | Where | Why |
|---|---|---|
| `playwright` | `package.json` devDependency | Screenshots, smoke test, image rendering. Not used by the Django app. |
| `@axe-core/playwright` | `package.json` devDependency | Accessibility checks. |
| Lighthouse | `npx lighthouse@12` on demand | Not installed in the project. |
| Archivo, IBM Plex Mono | `gym/static/gym/fonts/` (OFL, licence file included) | Typography. |

No Python dependency changed; nothing was added to `requirements.txt`.

## Known limits
1. **`/admin` is still heavy** (1.08 MB HTML, Lighthouse perf 46) because `admin_dashboard` renders every booking and
   training. The UI pages them client-side, but the bytes still travel. Two backend changes, outside this frontend-only task, would fix it:
   `django.middleware.gzip.GZipMiddleware` (the same page gzips to 42 KB) and server-side pagination for bookings.
2. Measurements are from Django's `runserver` on localhost; production (Gunicorn + WhiteNoise on Render) will differ.
3. `<input type="date|time">` follow the browser's locale (e.g. 12-hour clock in en-US) — native controls, not styled.
4. Dark theme follows the OS setting; there is no manual switch.
5. `/tests` still blocks for ~40 s while the suite runs; the page now warns and shows progress, but a background job
   would be the real fix.
6. Screenshots in `before/` and `after/` come from the same seeded database, but the smoke test changed a few balances
   and bookings in between, so some numbers differ.
7. The interface is English only (the README already lists multi-language as missing).

## Worth doing by a person
- A real logo / wordmark for the club (the current mark is a simple barbell glyph) and real photos of the gym for the
  login panel.
- Decide on items 1 and 5 above (backend).
- Kazakh and Russian translations: template text can be wrapped in `{% translate %}`; the flash messages come from `gym/services.py` and need `gettext` there.
- A short usability check with two or three members on phones: the timetable is the main screen.

## How to reproduce
See "How to run the review setup" in [`PROGRESS.md`](PROGRESS.md). Scripts: `scripts/screens.mjs` (screenshots),
`scripts/a11y.mjs` (axe), `scripts/smoke.mjs` (flows), `scripts/lighthouse.mjs`, `scripts/compare.mjs`
(this comparison page), `scripts/make-images.mjs` (OG image and touch icon), `scripts/crop.mjs` (crop tall screenshots).
