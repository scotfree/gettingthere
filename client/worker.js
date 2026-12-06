// The game server, running in the browser.
//
// This worker is a transport, nothing more: it boots Python (Pyodide), loads the
// same sim/ and server/ code the dev server runs, and answers the page's API calls
// by passing them to server/api.py. Games live in IndexedDB via an IDBFS mount, in
// the same write-once file layout as on disk. Swapping this for a remote server
// only means pointing the page at an HTTP endpoint instead (see `connect` in
// index.html); nothing in the client or the Python changes.
"use strict";
const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.27.7/full/";
importScripts(PYODIDE + "pyodide.js");

const status = text => postMessage({ type: "status", text });
let py, handleJson;

const ready = (async () => {
  status("Loading Python runtime…");
  py = await loadPyodide({ indexURL: PYODIDE });
  status("Loading numpy…");
  await py.loadPackage("numpy");
  status("Loading ship systems…");
  const manifest = await (await fetch("manifest.json", { cache: "no-cache" })).json();
  const FS = py.FS;
  const write = async (src, dst) => {
    const text = await (await fetch(src, { cache: "no-cache" })).text();
    const dir = dst.slice(0, dst.lastIndexOf("/"));
    FS.mkdirTree(dir);
    FS.writeFile(dst, text);
  };
  await Promise.all([
    ...manifest.python.map(f => write("py/" + f, "/app/" + f)),
    ...manifest.scenarios.map(f => write("scenarios/" + f, "/app/scenarios_data/" + f)),
  ]);
  // saved games persist in IndexedDB
  FS.mkdirTree("/games");
  FS.mount(FS.filesystems.IDBFS, {}, "/games");
  await new Promise((ok, bad) => FS.syncfs(true, e => e ? bad(e) : ok()));
  py.runPython(`
import sys
sys.path.insert(0, "/app")
from server import api, turns
STORE = turns.LocalStore("/games")
def handle_json(method, path, body):
    return api.handle_json(STORE, "/app/scenarios_data", method, path, body)
`);
  handleJson = py.globals.get("handle_json");
  status("ready");
})().catch(e => { postMessage({ type: "fatal", text: String(e) }); throw e; });

const persist = () => new Promise((ok, bad) => py.FS.syncfs(false, e => e ? bad(e) : ok()));

onmessage = async ({ data }) => {
  const { id, method, path, body } = data;
  try {
    await ready;
    const out = JSON.parse(handleJson(method, path, body ? JSON.stringify(body) : ""));
    if (method !== "GET") await persist();
    postMessage({ type: "reply", id, ...out });
  } catch (e) {
    postMessage({ type: "reply", id, status: 500, body: { error: String(e) } });
  }
};
