# Progress log (frontend redesign)

Branch: `frontend-redesign` (baseline commit `50cb5fa`). Nothing pushed, nothing deployed.

## How to run the review setup
```bash
# throwaway seeded DB, never the real gym.db
export DATABASE_PATH="$PWD/design-review/.design.db"     # *.db is gitignored
.venv/Scripts/python.exe manage.py migrate && .venv/Scripts/python.exe manage.py seed_demo
.venv/Scripts/python.exe manage.py runserver 127.0.0.1:8010 --noreload
npm install && npx playwright install chromium            # dev-only tooling (package.json)
node scripts/screens.mjs design-review/after              # ONLY=regex SCHEMES=light,dark optional
node scripts/a11y.mjs                                     # axe-core on every page
.venv/Scripts/python.exe manage.py test --noinput          # 97 tests
```

## Constraints found in the code (must keep)
- Stack: Django 5.2 templates (DTL), no build step, styles were inline in `templates/_style.html`.
- Tests and CI read page text: `Tests: N / N passed` (CI regex), `Payments &amp; Revenue Overview`, `Club occupancy`
  (home + admin), `&lt; 2h left: 50% refund`, `(50% late cancel)`, `partial_refund`, `All bookings` (admin only;
  must **not** appear on the member page), export URLs on `/admin`, `Timed out`, test group names and docs on `/tests`,
  `name="csrfmiddlewaretoken" value="..."`, a `/reset-password/<token>` link on the forgot page.
- Backend emits badge classes `""`, `grey`, `amber`, `red`, `blue` (audit + load); kept as the badge vocabulary.
- Message tags map to CSS classes `ok`, `err`, `notice` (settings.MESSAGE_TAGS) — kept.

## Decisions
1. **No backend changes.** Views, services, URLs, settings untouched. All new UI logic is template-side
   (`regroup`, `now`) or a small progressive-enhancement JS file.
2. **Static files from `gym/static/gym/`** (found by the default AppDirectoriesFinder — no settings change needed;
   WhiteNoise + `collectstatic` already in CI/Render).
3. **Fonts self-hosted** (OFL): Archivo variable (wght+wdth, latin, 90 KB, preloaded) + IBM Plex Mono 400 (15 KB).
4. **Dev-only Node tooling**: `playwright` (screenshots) and `@axe-core/playwright` (a11y). Not used at runtime;
   `node_modules/` gitignored.
5. Screenshots are JPEG q78, full-page capped at 12,000 px (the old admin page is 105,770 px tall).

## Log
- [x] Step 0: branch, baseline commit, tests green (88/88), design DB seeded.
- [x] Step 1: screenshots `before/`, `AUDIT.md`.
- [x] Step 2: `DIRECTION.md`.
- [x] Tokens + base shell (header/nav/footer/messages) — `gym/static/gym/app.css`, `templates/base.html`
- [x] Member home: timetable grouped by day (`regroup`), per-row state, wallet/occupancy side column
- [x] Auth pages: split layout, messages next to the form, live password checklist, reveal button
- [x] Admin: tabs (hash-synced), filter + paging (25/50 rows), dirty-row marking, one form per table
- [x] Stats, Audit, Tests, 404/500
- [x] Dark theme via `prefers-color-scheme` (tokens only)
- [x] axe: 0 violations (light/dark × 1440/390, all pages incl. admin tabs and 404)
- [x] Lighthouse before/after (`lighthouse-*.json`; baseline served from a git worktree of `50cb5fa`)
- [x] Pass 2: admin weight (slim rows, pre-paint paging), stats spacing, audit alignment, tablet layouts, auth messages
- [x] Pass 3: dark mode check, test-name wrapping, scrollbar gutter, OG image + touch icon, cache-busting `?v=4`
- [x] after/ (light + dark), REPORT.md, compare.html; final: 88/88 tests, 32/32 smoke, 0 axe violations, CI `/tests` regex OK

- [x] Merge of `origin/main` (PR #6: refund deadline, time-conflict rule, weekly calendar) into the new design:
      97/97 tests, 47/47 smoke (15 new: calendar, week links, conflict rule, refund deadline, confirm text,
      auto-hiding success messages), 0 axe violations (incl. `?week=1`), new home/calendar/bookings screenshots.

- [x] Screenshots `before/`, `after/` and `compare.html` moved to the branch `design-review-assets` (kept out of `main`);
      Lighthouse re-run after the merge: `lighthouse-merge.json`.

## Next (for a human / backend task)
- GZipMiddleware + server-side pagination for `/admin` bookings (see REPORT "Known limits").
- Brand mark and photography; translations.

## Decisions (pass 1)
6. Book button reflects state instead of failing after POST: booked → "Booked" tag; full → "Full"; past → "Ended";
   expired membership → disabled + note; price > balance → "Top up" link. Server checks are unchanged.
7. Admin page: 2,059 booking forms → one shared `<form id="booking-cancel">` + `form=`/`name`/`value` buttons
   (same POST body: `booking_id`, `next=admin`, CSRF). Same for member actions. Cuts HTML weight a lot.
8. Destructive actions get `data-confirm` (late cancel, admin cancel, delete training, expire, role change).
9. Capacity meters are neutral grey; amber only at ≥90%, red only when full (was green/orange everywhere).
10. Kept every string tests/CI read (see "Constraints").
11. Screenshots: `scripts/screens.mjs` gained states (admin tabs, edited row, member with bookings, expired member,
    menus); 404 needs a DEBUG=0 server (`PROD_BASE`, after `collectstatic`).

