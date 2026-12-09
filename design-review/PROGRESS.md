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
.venv/Scripts/python.exe manage.py test --noinput          # 88 tests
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
- [ ] Tokens + base shell (header/nav/footer/messages)
- [ ] Member home
- [ ] Auth pages
- [ ] Admin (sections, filters, inline edit)
- [ ] Stats, Audit, Tests, 404/500
- [ ] Dark theme
- [ ] Pass 2/3, axe, Lighthouse, after/, REPORT.md, compare.html
