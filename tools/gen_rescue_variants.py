"""Generate the "rescue" variants: a base scenario knocked out of its stable state.

    python tools/gen_rescue_variants.py      # writes scenarios_data/<base>-<variant>.json

Each variant copies a base scenario and changes only its starting state (and, for a
damaged ship, a stack). Left alone it crashes before its goal; a few well-placed
nudges bring it back to the base scenario's own stable state. The rescue that was
found is in the description, and tests/test_scenarios.py pins both halves (dies
untouched; the rescue reaches the base attractor).

Scenarios without a restoring force are skipped on purpose: turning-season has no
births and nothing regrows, so any fault that matters is permanent; ring-valley's
untouched state is a single survivor; big-mess already collapses unless nudged.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "scenarios_data"

VARIANTS = {
    "arky-type-crowded": {
        "base": "arky-type",
        "name": "Arky Type: Crowded",
        "stock": {"hall": {"person": 10}, "garden": {"food": 4}},
        "story": (
            "Ten crew crammed into the hall instead of three, and four rations left lying in the garden. "
            "Left alone, everyone is dead by turn 12. One well-placed nudge brings back Arky Type's own "
            "28-turn boom and bust (3 to 10 people): a pantry or keep_air row in the hall on turn 0 or 2. "
            "Almost any other single nudge fails."),
        "rescue": {0: [["hall", "pantry"]]},
    },
    "first-flight-damaged": {
        "base": "first-flight",
        "name": "First Flight: Hull Damage",
        "stock": {"farm": {"life": 8}, "hull": {"nudge": 4}},
        "stacks": {"hull": [["conduct", 10]]},
        "story": (
            "A micrometeorite shower: the hull has lost four of its fourteen radiator panels (conduct rows), "
            "and the farm is down to 8 plants. The ship makes 12 heat a turn and can now shed 10, so heat "
            "backs up, scorches the farm and kills the crew by turn 9. A repair kit of 4 nudges sits at the "
            "hull: put at least two conduct rows back within the first three turns and the crew returns to "
            "First Flight's seven. Wait until turn 3 and only two survive, living on the recycler."),
        "rescue": {0: [["hull", "conduct"], ["hull", "conduct"]]},
    },
}


def build(key: str) -> dict:
    v = VARIANTS[key]
    data = copy.deepcopy(json.loads((DATA / f"{v['base']}.json").read_text()))
    locs = {l["id"]: l for l in data["locations"]}
    for loc, kv in v.get("stock", {}).items():
        res = locs[loc].setdefault("resources", {})
        for r, n in kv.items():
            if n:
                res[r] = n
            else:
                res.pop(r, None)
    for loc, stack in v.get("stacks", {}).items():
        locs[loc]["stack"] = stack
    data["description"] = v["story"] + f" About {data.get('name', v['base'])}: " + data.get("description", "")
    data["name"] = v["name"]
    if data.get("background"):
        data["background"] = dict(data["background"])  # the image file stays beside the base scenario
    return data


def main():
    for key in VARIANTS:
        (DATA / f"{key}.json").write_text(json.dumps(build(key), indent=1) + "\n")
        print(f"wrote scenarios_data/{key}.json")


if __name__ == "__main__":
    main()
