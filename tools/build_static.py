"""Build the static, server-less site (for GitHub Pages or any static host).

    python tools/build_static.py [--out site]

The output runs the game entirely in the browser: client/worker.js boots Pyodide
and serves the API from the same sim/ and server/ Python the dev server uses.
Only the transport differs; the HTTP server (server/app.py) is not shipped.
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PYTHON = ["sim/__init__.py", "sim/engine.py", "sim/orders.py", "sim/scenario.py", "sim/serialize.py",
          "sim/world.py", "server/__init__.py", "server/api.py", "server/turns.py"]
CONFIG = '<script>window.GT_BACKEND = "worker";</script>'


def build(out: Path) -> None:
    if out.exists():
        shutil.rmtree(out)
    (out / "py").mkdir(parents=True)
    (out / "scenarios").mkdir()
    html = (ROOT / "client/index.html").read_text()
    assert "<!-- GT_CONFIG -->" in html, "index.html lost its GT_CONFIG marker"
    (out / "index.html").write_text(html.replace("<!-- GT_CONFIG -->", CONFIG))
    for f in ("logo.svg", "favicon.svg", "worker.js", "talk.js"):
        shutil.copy(ROOT / "client" / f, out / f)
    for f in PYTHON:
        (out / "py" / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / f, out / "py" / f)
    scenarios = sorted(p.name for p in (ROOT / "scenarios_data").glob("*.json"))
    for f in scenarios:
        shutil.copy(ROOT / "scenarios_data" / f, out / "scenarios" / f)
    for p in (ROOT / "scenarios_data").iterdir():  # background images etc., fetched by the page
        if p.suffix in (".svg", ".png", ".jpg", ".webp"):
            shutil.copy(p, out / "scenarios" / p.name)
    (out / "manifest.json").write_text(json.dumps({"python": PYTHON, "scenarios": scenarios}, indent=1))
    (out / ".nojekyll").write_text("")  # serve files as-is
    print(f"built {out} ({len(PYTHON)} python files, {len(scenarios)} scenarios)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "site"))
    build(Path(ap.parse_args().out))
