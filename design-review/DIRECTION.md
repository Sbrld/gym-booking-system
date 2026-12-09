# Direction: "the timetable board"

The product is a university gym's class timetable with a wallet. Members (students, mostly on phones) want one thing:
*what's on, is there a place, book it.* Admins (staff, desktop) want to edit the week and see who did what.

- **Mood:** a well-printed sports-club timetable / scoreboard: ink on paper, confident wide headings, numbers you can scan.
  Calm and exact rather than "energetic". One loud colour, used rarely.
- **Type does the work (Vercel):** Archivo variable — wide (wdth 112–118) and heavy for headings and big numbers, normal width
  for UI text; IBM Plex Mono only for machine things (IDs, timestamps, test names). Tabular numbers for every time and price.
- **Show the product (Linear):** the timetable is the hero of the member page, grouped by day, with the state of each
  class (free / few left / full / booked / past) visible before you click. No marketing copy inside the app.
- **One clear sentence (Stripe):** each page opens with one line that says what it is for, in the club's real rules
  ("Cancel 2 h or more before the start for a full refund").
- **Colour discipline:** graphite neutrals (12 steps) + a single *volt* accent `#D4F53C`, which only ever appears as a fill
  under ink text (primary action in dark mode, "booked" marker, current-hour column, selection). Primary buttons are ink.
  Semantic green / amber / red only for status, never decoration.
- **Surfaces:** flat. 1 px hairlines and space instead of shadowed cards; shadows only for things that float (menus, sticky bars).
- **Motion:** 120 / 200 / 320 ms, one ease-out curve, only for state changes (hover, menu, row saved). Nothing animates on load.
- **Avoid:** blue/purple gradients, gradient text, glass, emoji, identical shadowed KPI cards, all-caps micro-labels everywhere,
  centred everything, invented numbers or testimonials.
