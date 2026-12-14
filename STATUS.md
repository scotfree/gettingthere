# Getting There: status

*The one-page answer to "where are we?". Keep this current when something ships.
Last updated: December 2026.*

## In one paragraph

A generation-ship town builder where everything is **resources** (counted tokens) and
**transforms** (input multiset → output multiset) evaluated over a graph of
**locations**. Nothing persists unless a transform re-emits it (universal decay).
Each location runs a **priority stack** of single-use rows, top first; the player's
only verb is spending a **nudge** (itself a resource) to insert a row at the top of
a stack. The game is **playable in a browser**: a static GitHub Pages site runs the
real Python engine and server in a Web Worker, with saved games in the browser. A
scenario can set a journey length, and reaching it with anyone alive is a win.

## What exists

**Engine (`sim/`, pure, deterministic, integer).** Tagged edges and named input
sets (`local`, `nearby`, any edge tag), transport as ordinary transforms, single-use
rows, authored initial stacks, row-insert `actions` (culture that nudges by itself),
blank nudges collapsed by the player (`CollapseNudge`). Optional **inertia** persistence
(untouched stock stays; nothing vanishes except as a missing output) and **repeat** transforms
(one row fires as often as its inputs allow), and **encounter** transforms (mass action:
one row fires ⌊∏ pool^need / N⌋ times, so `fox + rat` meets as often as foxes × rats / N), and
**draw** transforms (`"draw": {"cards": n, "subject": r}`: each attempt draws n cards from
everything in the pool and fires only if enough are r; the engine's only chance, a splitmix64
stream keyed by seed, tick, location and row, so games still replay exactly; each new game's seed
comes from its id). Without `draw` a row behaves exactly as before. Replays record every fired
row, every skipped row with its shortfall, and what crossed each edge.

**Server (`server/`).** `api.py` is the whole API as function calls (`handle`,
`handle_json`); `turns.py` is the write-once turn store (`state/`, `orders/`,
`replay/`, `ended.json`) with goal checking; `app.py` is a thin stdlib HTTP adapter.
The same `api.py` runs in the browser via `client/worker.js` (Pyodide + IndexedDB).
Kept deliberately separate so a real remote server is a drop-in later.

**Client (`client/index.html`, one file, vanilla JS).**
- Map with **Local** view (cards: stock chips, stack, flows on edges) and **Global**
  view (disc per location: size = people, rings = food/air/waste; hover tips; click
  selects). Optional scenario **background image**. In Local the wheel zooms about the
  pointer and dragging pans; zoom out past the whole deck and it hands over to Global;
  scroll up in Global to dive back into Local.
- **Restart** (top bar): a fresh game from this game's own copy of its scenario
  (`POST games {"from": id}`); the old game stays in the list.
- **Status icons** over each location (both views, and on the phone): ☠ died there last
  turn (rows that took more people than they gave back, or under decay people no row kept),
  person+ born there, ✓✦ nudged there last turn (rows new at the top of its stack), ✦ nudges
  to spend there now (Global; Local cards already show the count). Hover for the cause;
  click to select. Kept to four on purpose so they stand out.
- Right column of **collapsible panels**: Goals (journey line Earth → ship → star,
  goal list), **Command** (every room holding nudges; click one to open a transform
  picker with the recipe and Apply; queued nudges listed with ✕; End turn), Stock (now /
  Δ / used / lost / made), Priority stack, Transforms, Scenario. A new player sees only
  Goals and Command open. Rooms with nudges to spend wear a **red dotted ring** in both
  map views; clicking one selects it and opens its Command item.
- Bottom row (two slots): ship-totals chart (hover bar, click to jump turns) and the
  turn log (every row fired / idle / skipped with shortfall).
- **Draggable panels**: drag a title to reorder the right column, or drop it on a
  bottom slot to swap it with what is there. Layout and open/closed state persist
  (`gt.layout`, `gt.open` in localStorage).
- **Help** (top bar, and "The whole story →" in the Scenario panel): the scenario's full
  description, goals, stock glossary and the rules in five lines. The New game list shows
  each scenario's first sentence; hovering shows the full text and goal in a preview pane.
- Info pages for any transform or stock (click a name anywhere), resource hover
  highlighting across panels, Config JSON viewer, turn history (◀ ▶ Live).
- **Full** (desktop) and **Compact** (phone: swipe locations left/right, sheets
  up/down) interfaces. Top bar shows `Turn t / N`.
- **Flow** interface (third option in the interface menu; same game, same server, same
  panels): a verb-first map. Every transform that fired last turn is an arrow. One that
  drew across a road runs from the place it drew from to the place it fired, one lane per
  transform; one that used only its own stock is a loop on its place, set in the widest
  free direction. Labels read `name ×count`; width grows with the count; red took lives,
  green made them, otherwise the colour of the main stock moved. Hover a place for its
  stock and stack (fired rows marked); click it for a card on the map with its stack, and
  "Spend a nudge", which opens a picker of transforms (this stack's first) that queues one
  at the top (✕ takes it back). Esc or a click on the open map closes the card. No bottom
  row; the right column defaults to Ship totals, Goals and Transforms (the selected
  place's own first, each marked "fired ×n"), collapsible and draggable, saved as
  `gt.layoutFlow` / `gt.openFlow`. `renderFlow` in `client/index.html`.
- **Town** interface (fourth option; same game, data and panels as Flow): the ship drawn
  as a small isometric town on a canvas, animated. Each place is a plot whose look comes
  from its authored stack and starting stock (`townKind`): crops make a **field** (tilled
  rows, a crop tuft per plant, a barn), people a **house** (longhouse, lit windows),
  rows that only carry make a paved **lane**, fuel a **power** plant (dome, smoking stack,
  barrels, sparks), heat-only carrying rows a **radiator** (fins that glow with work),
  `space` a viewport of stars, foxes a **den**, a nesting rat a **burrow**. What a plot holds
  lies about it: people and animals wander, stores are crates, waste a heap, air rising
  bubbles, unspent nudges red pennants, unknown stocks small blocks in their colour.
  Roads are the edges; last turn's imports walk along them (people, animals, crates in
  the stock's colour, glowing heat and energy). Births (+), deaths (✝), nudges spent (✦)
  and things made (dots) rise and fade over the plot. Counts are shown 1:1 up to six, then
  on a square-root scale. Hover a plot for its stock and stack, a road for what crossed;
  click a plot for the Flow card (spend nudges there). `renderTown` / `townFrame`.
- **Voice turns** ("▶ Talk" on the turn log, "◉ TALK" in the Compact bar): reads a
  short recap of the turn (people with births and losses, food and air, nudges
  applied, up to six rooms with births or real shortages, turns to go), then says
  where you hold nudges and listens. Say "grow at the garden" in one breath, or a
  room then a transform; two misses read a numbered list (the room's own stack
  first). Also "undo", "end turn" (submits, then reads the new turn and carries on),
  "what happened", "list", "where", "repeat", "stop". Browser speech and recognition
  only (Chrome and Safari; HTTPS). The dialogue is pure and tested in Node:
  `client/talk.js`, `tests/talk.test.js`. Speech helpers adapted from
  `scotfree/storynode`.

**Hosting.** Push to `main` → `.github/workflows/pages.yml` runs the tests, builds
`site/` with `tools/build_static.py`, and deploys to GitHub Pages. Locally:
`python -m server` (port 8765).

## Scenarios (`scenarios_data/`)

| scenario | stocks | behaviour untouched | goal |
|---|---|---|---|
| `arky-type` | person, plant, air, food, nudge | hall ↔ lanes ↔ garden ring; 28-turn boom/bust (3 ↔ 10 people) from turn 3. One `grow` nudge/turn in the garden steadies it at 9–10. Deck-plan background. | survive 100 |
| `first-flight` | person, life, stores, waste, energy, heat, fuel | a closed loop on 5 locations (core, hall, farm, hull, space) under **inertia**: matter is conserved, energy flows fuel → heat → space. Settles at 7 people from any crew of 2–12, farm breathing on a 2-turn cycle from turn 2. A harvest nudge a turn eats the farm (2 left on the recycler); a recycle nudge a turn feeds 13 but kills the farm; too little radiator cooks everyone slowly. | survive 100 |
| `arky-type-crowded` | as Arky | 10 crew in the hall, 4 food in the garden: dead by turn 12. One well-placed nudge (`pantry` or `keep_air` in the hall, turn 0 or 2; 4 of ~200 single choices) restores Arky's own 28-turn 3 ↔ 10 cycle. | survive 100 |
| `foxes-and-rats` | rat, fox | Lotka–Volterra on 3 locations (burrow → hold → den), no people and no goals: a demonstration. Foxes in the den hunt the hold by **encounter** (fires foxes × rats / 1000 times), each meal raises a kit, one in six hungry foxes die; rats left in the hold breed 7 → 8 and a safe pair in the burrow sends 2 out a turn. One cycle of period 44 (rats 16–518, foxes 19–587, fox peak a few turns after the rat peak), on it from turn 0 and reached from any start with foxes. | none |
| `mss-lotka-volterra` | rat, fox, cover | One room, three transforms, no people, no goals. Each fox hunts by **draw**: 3 cards from the hold (one per rat, fox and cover), eats if 2 are rats and raises a kit; rats breed 7 → 8, hungry foxes die 1 in 6. 150 inert cover sets the scale: noisy, never-identical boom and bust (rats ~20–125, foxes ~6–60) from any start, no die-off over thousands of turns. Foxes dilute the deck too, but alone (cover 0) the rats are hunted out within ~15 turns. | none |
| `first-flight-damaged` | as First Flight | 4 of 14 radiator rows lost, farm down to 8 plants, a repair kit of 4 nudges at the hull: dead by turn 9. Two `conduct` nudges at the hull within the first three turns bring back 7 crew; later, only 2 survive. | survive 100 |
| `big-mess` | same as Arky | generated 10x10 deck (`tools/gen_big_mess.py`, seed 5): 82 → ~30 people, holds ~40 turns, dead by ~55. A `grow` nudge in every garden holds ~32. Deck-plating background with bulkheads. | survive 100 |
| `turning-season` | 14 types incl. energy, waste, field states, charter | exact period-3 crop rotation from turn 2 (farm food 18 → 10 → 5) | survive 60 |
| `ring-valley` | buildings, wood, culture | tagged roads both ways; `back_to_the_land` culture inserts rows on its own | survive 50 |
| `simple-world`, `sample-world` | minimal | reference examples | none |
| `cooler_ridge` | — | **broken**: uses undeclared `chapel` | — |

Tests: `python -m pytest -q` (50 tests; scenario attractors are pinned, so a balance
change shows up as a test failure on purpose).

**Rescue variants** (`tools/gen_rescue_variants.py`) knock a base scenario out of its
stable state: untouched they crash, a few well-placed nudges bring back the base
attractor. Skipped: `turning-season` (no births, nothing regrows, so any fault that
matters is permanent), `ring-valley` (its untouched state is one survivor),
`big-mess` (already collapses unless nudged).

## Lessons so far (details in GDD §10)

- Deterministic and bounded ⇒ eventually periodic; the craft is choosing the attractor.
- Delay makes dynamics, and topology (empty corridor locations, evaluation order) is
  the cheapest way to make delay. Fields-as-clocks were a shortcut.
- Big loose maps freeze into enclaves unless there is a slow variable (a depleting
  starting stock) driving a gradual slide.
- Stack order decides who eats; that is why nudges matter.

## Open threads and ideas

Decisions waiting on the designer:
- Should **food be green everywhere** (it is green on Global rings, orange elsewhere)?
- **`turning-season` loophole**: its farm work rows use a `power` input set, which
  also lets them draw person/food/air from the engine. Close it with per-resource
  input sets, or by hauling energy explicitly?
- **May blank nudges travel?** Arky and turning-season relay them; GDD §6 says they
  are spent where minted (see GDD §9).

Next steps that have come up:
- **Voice, next**: push-to-talk (hold) as an alternative to the open mic; spoken
  aliases per transform in scenarios ("plant more" means `grow`); answer questions
  ("what's at the hall?"); storynode's better voices (Kokoro in-page, or OpenAI TTS
  with the player's key).
- **Harder goals / tiered victory**: arrive with ≥ P people, keep a stock above a
  floor, culture intact. Today every scenario survives its journey untouched except
  Big Mess.
- **Big Mess readability**: tint background tiles by room kind; a power/energy stock
  if rooms should depend on a generator; Local view of 100 rooms is a large
  scrolling canvas (zoom is the eventual answer).
- **Restrict nudge targets** per location (short dropdown instead of every transform).
- **Remove / demote** vocabulary for stacks (insert-at-top only today; stacks only grow).
- Fix `cooler_ridge`; re-run the notebooks (their prose still describes a retired model).
- Platform: AWS (Cognito/S3/Lambda) per `mvp-implementation.md`, multiplayer, turn
  cadence. Not started.

## Working conventions

Development happens on a `claude/...` branch; the designer asks for merges to `main`
explicitly, and `main` deploys the live site. Existing saved games keep the copy of
the scenario they were created with, so scenario changes need a new game to show.
