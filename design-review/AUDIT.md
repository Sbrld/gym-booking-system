# Design audit — before

Screenshots: `design-review/before/*.jpg` (1440 / 768 / 390 px, light only — the site has no dark theme),
on the branch [`design-review-assets`](https://github.com/Sbrld/gym-booking-system/tree/design-review-assets/design-review) (not in `main`).
Captured from a throwaway seeded database (`seed_demo`: 35 members, 171 trainings, 2,059 bookings).
Scores are 1–10. Criteria: **Hier**archy, **Type**, **Space** (spacing & rhythm), **Color** (& contrast),
**Cons**istency, **Polish**, **Resp**onsive, **States**, **A11y**, **Speed**.

## Global shell (header, nav, messages, base styles)

| Hier | Type | Space | Color | Cons | Polish | Resp | States | A11y | Speed |
|---|---|---|---|---|---|---|---|---|---|
| 3 | 3 | 4 | 4 | 4 | 2 | 3 | 3 | 3 | 7 |

- The product name is an `<h1>` on every page, so each page's real title is an `<h2>`; heading order is wrong everywhere.
- No real header: the brand, a "Logged in as…" sentence, role/membership badges, the balance and the nav are all one wrapping row.
  The balance (the member's key number) is plain inline text.
- `system-ui` everywhere, sizes chosen ad hoc (12/13/14/20/22 px with no scale), no tabular numbers for times and money.
- Default bootstrap-like blue `#2563eb` on every button; red "danger" and grey "secondary" have the same weight, so nothing
  says which action is primary. Colours are hard-coded in ~60 places; no tokens.
- Flash messages are plain coloured boxes with no icon, no role (`role="alert"`/`status`) and no way to dismiss them.
- No `<header>/<nav>/<main>/<footer>` landmarks, no skip link, no `lang` on `<html>`, no favicon, no meta description or
  theme colour. Focus ring exists (good) but is a pale `#93c5fd` that is hard to see on white.
- 390 px: no mobile nav; nav links wrap; tables make the page **509 px wide** (horizontal scroll of the whole page).
- Generic look: "default Bootstrap admin from 2015". Nothing says gym, timetable or this university club.

## Login / Register / Forgot / Reset password

| Hier | Type | Space | Color | Cons | Polish | Resp | States | A11y | Speed |
|---|---|---|---|---|---|---|---|---|---|
| 3 | 3 | 3 | 5 | 5 | 2 | 5 | 4 | 5 | 9 |

- Bare form in the top-left of an empty 1440 px canvas; 192 px wide inputs; labels with colons and `<br>`.
- No explanation of what the product is before you sign in.
- Errors are only a red box at the top; the field is not marked, and the input keeps no `autocomplete` hints on login.
- Password rule ("at least 8 characters, letter + digit") is 13 px grey text under the field.
- Forgot password: the dev reset link is a raw URL that breaks mid-word on mobile.
- Invalid reset token page: error box plus a bare link, with no message about what to do.

## Member home `/` (main scenario: find a training → book → see/cancel bookings → wallet)

| Hier | Type | Space | Color | Cons | Polish | Resp | States | A11y | Speed |
|---|---|---|---|---|---|---|---|---|---|
| 3 | 3 | 3 | 4 | 4 | 3 | 2 | 3 | 4 | 6 |

- The first screen is a decorative occupancy chart; the actual timetable starts below the fold, after a wallet bar
  and a search form. Primary task buried.
- The timetable is one long flat table (~50 rows, 3,700 px) with full ISO dates repeated on every row; no grouping by day,
  so you cannot scan "what's on Thursday evening".
- Every row has the same blue "Book" button, even for sessions that are **full**, **already booked by you** or **past** —
  the user only learns from an error after the POST.
- Occupancy cell crams a bar + coloured pill + "12 left (8 / 20)" in 3 font sizes.
- "My bookings" and "Payments" are tables with 7 columns, mostly timestamps to the second.
- Expired membership: nothing on the page says booking will fail.
- Empty states are a bare table row ("No sessions found.").
- 390 px: 7-column tables squeeze to one word per line; dates wrap over 3 lines; page scrolls horizontally.
- Tab order: the chart's day buttons come before the search.

## Admin `/admin`

| Hier | Type | Space | Color | Cons | Polish | Resp | States | A11y | Speed |
|---|---|---|---|---|---|---|---|---|---|
| 2 | 3 | 3 | 3 | 4 | 2 | 1 | 3 | 3 | 2 |

- **105,770 px tall** at 1440 px: every training (171 editable rows) and **every booking (2,059 rows with a form each)**
  are rendered on one page. No way to find a member or booking without Ctrl+F. The single worst problem on the site.
- No sub-navigation between Revenue / Activity / Trainings / Members / Bookings / Payments.
- "Create training": inputs have placeholders but no labels (capacity and price have only a `title`).
- The edit grid shows 171 × 6 bordered inputs: a wall of boxes. No indication that a row was edited and not saved.
- Big saturated blue/red Save/Delete pair repeated 171 times; Delete is as loud as Save.
- Member actions: "Expire / Make Admin / Demote" all look alike; destructive ones have no confirmation.
- Revenue cards: `$28104.00` without thousands separators.
- Mobile: unusable (13 MB screenshot, horizontal scroll everywhere).

## Stats `/stats`

| Hier | Type | Space | Color | Cons | Polish | Resp | States | A11y | Speed |
|---|---|---|---|---|---|---|---|---|---|
| 4 | 4 | 5 | 4 | 5 | 4 | 5 | 5 | 5 | 9 |

- Four identical KPI cards (uppercase label + number) — the generic dashboard pattern; no context for the numbers.
- "Fullest trainings" bar column is red/orange for everything — red reads as an error, not as "popular".
- Trainer table: bookings as raw numbers, no relative bar; three tables look the same.

## Audit log `/admin/audit`

| Hier | Type | Space | Color | Cons | Polish | Resp | States | A11y | Speed |
|---|---|---|---|---|---|---|---|---|---|
| 5 | 4 | 5 | 5 | 5 | 4 | 4 | 5 | 4 | 9 |

- Reasonable structure, but the filter bar is a white card with unlabelled controls (`title` only).
- "By type" card mixes chips into a KPI grid. "Export CSV" is a dark-grey block unrelated to other buttons.

## Tests `/tests`

| Hier | Type | Space | Color | Cons | Polish | Resp | States | A11y | Speed |
|---|---|---|---|---|---|---|---|---|---|
| 4 | 3 | 4 | 5 | 5 | 3 | 3 | 4 | 5 | 6 |

- 16 tables in a row, each with an almost always empty "What it checks" column. The good news (88/88) is a plain h2.
- Test names in proportional font; long names wrap badly at 390 px.
- The page takes ~40 s to load (runs the suite) with no hint beforehand that it is slow — the nav link gives no warning.

## 404

- With `DEBUG=1` Django's debug page; in production Django's plain "Not Found" text. No branded 404 / 500.

## Where it looks "template / generated"

- Uniform blue buttons + pastel pills + `rounded 8–10px` white cards with a soft shadow: the default admin-kit look.
- Four identical KPI cards on Stats, three on Admin, four on Audit.
- Uppercase 12 px card labels with letter-spacing, everywhere.
