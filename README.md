# gettingthere
Generation Ship System Builder
![cover](debatetitle.png)

## Play locally

```
pip install -r requirements.txt
python -m server          # then open http://127.0.0.1:8765
```

Pick a scenario under **New game…**. Click a location to see its stock and priority
stack. Spend the blank nudges (✦) held there to insert a row at the top of the stack,
then **End turn** (or press Enter). Edges light up with what actually crossed them,
and ◀ ▶ (or clicking the chart) steps back through history. Games are saved as
write-once JSON under `games/` (`state/`, `orders/`, `replay/` per turn), the same
layout `mvp-implementation.md` plans for S3.

- `sim/`: the pure engine (unchanged contract; scenarios may now author `stack`s)
- `server/`: the game server. `api.py` is the whole API as plain function calls,
  `turns.py` the write-once turn processor; `app.py` is just an HTTP transport for them
- `client/index.html`: a single-page vanilla JS client, no build step
- `client/worker.js`: the same server running in the browser (Pyodide), for static hosting

## Play in the browser, no server (GitHub Pages)

```
python tools/build_static.py          # writes site/
python -m http.server --directory site 8000
```

The static build boots Python in a Web Worker (Pyodide, from a CDN; about 10 MB on
first visit), loads the same `sim/` and `server/` code, and saves games in the
browser's IndexedDB. The page talks to it exactly as it talks to the HTTP server:
add `?backend=http` (and set `window.GT_API_BASE`) to point the same page at a
remote server instead. `.github/workflows/pages.yml` tests, builds and deploys
`site/` to GitHub Pages on every push to `main`.

## Scenarios

| file | what it shows |
|---|---|
| `arky-type` | four stocks, a ring of rooms; corridor delay drives a 28-turn boom and bust. Goal: 100 turns. |
| `big-mess` | generated 10x10 deck (`tools/gen_big_mess.py`); slides to collapse by ~turn 55 unless gardens are nudged. Goal: 100 turns. |
| `turning-season` | exact three-turn crop rotation (stock *and* stacks repeat) from turn 2. Goal: 60 turns. |
| `ring-valley` | tagged roads, a nudge economy and a culture that nudges stacks by itself. Goal: 50 turns. |
| `simple-world`, `sample-world` | minimal examples |
| `cooler_ridge` | currently broken (uses an undeclared `chapel` resource) |

## Docs

Start with **`STATUS.md`** (what exists now, open threads, ideas). Then
`generation-ship-GDD.md` (design intent and lessons), `generation-ship-IMPLEMENTATION.md`
(engine and scenario format), `mvp-implementation.md` (platform), `ECOSYSTEMS.md` and
`DISEASE.md` (dynamics notes). `CLAUDE.md` holds working notes for Claude sessions.
