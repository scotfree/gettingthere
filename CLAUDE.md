# Notes for Claude sessions in this repo

Read `STATUS.md` first: it is the current state, scenario catalogue and open threads.
Design intent is in `generation-ship-GDD.md` (§10 = lessons from scenarios), the
engine and scenario format in `generation-ship-IMPLEMENTATION.md` (§3.1 lists every
scenario key). Update `STATUS.md` (and the GDD/IMPLEMENTATION docs where relevant)
whenever you ship something, so other surfaces can be pointed at it.

## Layout and commands

- `sim/`: pure deterministic engine. No I/O, no clock, no randomness. The notebooks
  in `notebooks/` and the server are peer consumers; never make `sim/` depend on them.
- `server/api.py`: transport-free API (`handle(store, scenarios_dir, method, path, body)`).
  `server/turns.py`: write-once game store and turn processing (goals, `ended.json`).
  `server/app.py`: stdlib HTTP adapter only. Keep logic out of the adapters, so the
  in-browser server (`client/worker.js`) and a future remote server stay equivalent.
- `client/index.html`: the whole client, vanilla JS, no build step.
- `scenarios_data/*.json` (+ optional background images beside them).
  Generated scenarios have their generator in `tools/` (`tools/gen_big_mess.py`;
  `tools/gen_rescue_variants.py` derives the "crash unless nudged" variants from their bases).
- Run: `python -m server` → http://127.0.0.1:8765. Tests: `python -m pytest -q`.
  Static site: `python tools/build_static.py` → `site/` (gitignored).
- Screenshots: Playwright and Chromium are preinstalled in cloud sessions; drive the
  local server and use `openGame(id)` / `localStorage` keys `gt.game`, `gt.mode`
  (`local`/`global`), `gt.ui` (`full`/`compact`/`flow`/`town`), `gt.open`, `gt.layout`
  (Flow and Town keep their own side columns in `gt.layoutFlow` / `gt.openFlow`, `gt.layoutTown` / `gt.openTown`).

## Designer's preferences (learned the hard way)

- "New panel" means a **collapsible panel in the right-hand column**: add a key to
  `PANELS` (and `DEFAULT_LAYOUT.side`, `COMPACT_ORDER`, the compact page CSS), then
  fill it with `bodyOf(key)` / `setHint(key, html)` from a renderer. Panels are built
  once (`buildPanels`) and moved by `placePanels` per `S.layout`; players can drag
  them. The bottom row's two slots default to chart and log (always-on things);
  don't add to it. Nudges are spent in the **Command** panel (`renderCommand`).
- Clicking a map node **selects it and switches the side panels**; hover shows
  tips. Keep that behaviour in every view.
- Keep the look: black, red (`#e8401c`) slanted wordmark and titles, light-grey
  secondary text (`--muted`), monospace readouts, thin line art. Traveller cover
  homage + cassette futurism; abstract and clean.
- Keep the server separable from the client even when it runs in the browser.
- Prefer minimal stock vocabularies and topology (locations, tagged edges,
  evaluation order) over new stock types.
- Merge to `main` only when asked; it deploys the public site.

## Scenario-authoring tips

- Lab loop: build a scenario dict, run turns, detect the cycle by hashing
  `(stock.tobytes(), stacks)`; report start turn, period, and per-resource ranges.
  Check several starting states to see whether the attractor is robust.
- Row order is everything: birth above survival; harvest above keep rows; transport
  rows that should only pull from upstream must omit `local` from `input_sets`.
- Evaluation order decides who reads a neighbour's stock before it is consumed.
- Under `"persistence": "inertia"` (First Flight) the rules flip: nothing needs a keep
  row, but anything that should rot, starve or idle needs a `repeat` row at the bottom
  of its stack, and unspent nudges need a `lapse` row. Let jobs feed their worker.
  Exclude monotone stocks (fuel, heat piling up in space) from the cycle hash.
- Pin a new scenario's behaviour with a test (period/start, or survival with and
  without a simple nudge policy).
