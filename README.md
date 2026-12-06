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
- `server/`: local turn processor (`turns.py`) and a stdlib dev server (`app.py`)
- `client/index.html`: a single-page vanilla JS client, no build step

`scenarios_data/turning-season.json` is the showcase scenario. It settles into an
exact three-turn crop-rotation cycle (stock *and* stacks repeat) from turn 2.
