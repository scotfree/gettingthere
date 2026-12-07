# Getting There — MVP Platform Implementation

*The deployment and platform shape for the first playable prototype: how the game
runs as a real client/backend, and the tooling choices behind it. Read the GDD for
the "why" and the implementation guide for the sim core. This document captures
decisions, not API-level detail — the concrete implementation happens in a Claude
Code session with direct access to the codebase.*

**Status:** the local and static-hosting pieces are built; the AWS pieces (Cognito, S3,
Lambda) are not. `sim/serialize.py` and `server/turns.py` implement the write-once
layout below on a local directory (or the browser's IndexedDB). `server/api.py` is
the whole API as plain function calls; it is served either by a stdlib HTTP server
(`python -m server`) or by Pyodide in a Web Worker on a static GitHub Pages site
(`tools/build_static.py`, `.github/workflows/pages.yml`). The client is a single
vanilla-JS page (`client/index.html`). The game ends **arrived** when the scenario's
goals are met and **lost** at zero population (`ended.json`). See `STATUS.md`.

---

## 0. Scope

The smallest thing that gets us **one step past the notebook**: a browser client
where a player — or two, in different browsers — can look at the world, submit a
turn, and watch the result.

Explicitly **not** goals:

- Performance. Cold starts, polling, and reparsing JSON are all fine.
- Production readiness. No monitoring, retries, or cost optimization.
- Security against real adversaries. There are none yet.
- Anything we'd run for strangers.

The point is to start exercising the gameplay loop through an interface, so we
learn what the loop feels like.

### The notebook stays separate

`notebooks/explore.ipynb` remains the sandbox for game mechanics, dynamics, and
balance work — the open items in `ISSUES.md` get worked there, not here. It's a
simulation-dynamics tool, not a gameplay model.

**The constraint this places on everything below:** `sim/` stays pure and
importable exactly as it is today. The notebook and the backend are two peer
consumers of the same shared library. No AWS imports in `sim/`, no I/O in `sim/`.
If the backend needs something, it wraps `sim/` rather than modifying it. Whatever
we change on the platform side, the notebook's use of the shared libraries has to
keep working.

---

## 1. Architecture in one paragraph

Everything lives in S3 as write-once JSON. A vanilla-JS browser client
authenticates with Cognito and uses the resulting temporary credentials to read
state and write turn orders directly to S3. A Lambda on a cron wakes up, checks
whether every player has submitted for the current turn, and if so reads the
previous global state plus the players' turn files, runs the turn through `sim`,
and writes a new global state file plus a per-player replay file. The client polls
or reloads to pick up the new state.

No persistent server. No database. No API Gateway. No queues or S3 event
notifications.

```
Browser (HTML + vanilla JS + Amplify)
    │  authenticate                        ┌──────────────┐
    ├─────────────────────────────────────▶│   Cognito    │
    │  ◀── temporary AWS credentials ──────└──────────────┘
    │
    │  read state / config / replay          ┌──────────┐
    ├───────────────────────────────────────▶│          │
    │  write turn orders                     │    S3    │
    └───────────────────────────────────────▶│          │
                                             └──────────┘
                                                  ▲ │
                          read state + orders      │ │  write state + replays
                                                  │ ▼
                                          ┌────────────────┐
                          cron ──────────▶│ Lambda         │
                          (scheduled)     │  imports sim/  │
                                          └────────────────┘
```

---

## 2. Decisions and rationale

Recording the *why* so a future session doesn't relitigate settled questions.

| Decision | Rationale |
|---|---|
| **S3 for all state, no DynamoDB** | Mechanics change weekly; freeform JSON tolerates schema churn better than even loosely-structured DB records. A database will be nicer downstream, but not while everything is in flux. Migrating later is cheap if storage access is isolated. |
| **Write-once files, never mutated** | Not append-only — genuinely one distinct file per turn (`global state turn 1`, `global state turn 2`, …). Each is a complete snapshot, so any turn loads in isolation. Full history for free: replay from the beginning, debug by reading the actual artifacts. |
| **File existence *is* submission state** | When a client submits, it drops a turn file at a known path. Listing those files tells us who has submitted; the game config says who *should*. No separate submission tracker to keep in sync. Cheesy at scale, excellent for separating concerns now. |
| **Cron Lambda, not S3-event triggers** | Avoids event/SQS/SNS plumbing. Latency is irrelevant in an async turn-based game, so a scheduled check that does nothing until everyone's in is fine. A manual "process now" button in the client can supplement it during development. |
| **Lambda, not Glue/Athena/Spark** | Same data flow as ETL — read some JSON, transform it, write JSON back — but ETL tooling brings distributed execution, checkpointing, fault tolerance, and cluster overhead we don't need. The difference is operational weight, not data flow. Our job reads a handful of small files and runs pure integer arithmetic; Lambda is the right size. |
| **Cognito + Amplify from the start** | We need real users eventually. Cognito solves *both* user identity and scoped S3 credentials in one setup, so doing it now avoids building a throwaway presigned-URL mechanism. Console-heavy to configure, light on client code. If it ever adds more complexity than it removes, we'd reconsider — but here it reduces it. |
| **Client writes directly to S3** | With Cognito handing out temporary scoped credentials, the client can read and write S3 itself. No API Gateway, no server in the write path. |
| **Vanilla JS, no React** | The interaction is "load JSON, render, submit JSON" — no callbacks-heavy SPA needs. No build tooling, no framework state. Libraries for graph drawing and animation are welcome; the framework isn't needed yet. Keep it lightweight even at the cost of polish. |
| **Turn inputs kept separate from state, not copied in** | DRY. The processor already reads the turn files to run the turn, so the orders are available then; no need to duplicate them into the state file. They stay as durable files, preserving the audit trail. Replay files, by contrast, *are* self-contained — they're the playback artifact, so they carry whatever orders shaped them. |

---

## 3. What lives in S3

Single bucket, everything as JSON. Two config files plus per-turn artifacts.

### Scenario config

The world blueprint — resource vocabulary, transforms, location DAG, initial
stocks, evaluation order. This is the existing `scenarios_data/simple-world.json`,
unchanged, loaded by `sim`. Shared: many games can reference one scenario.

### Game config

References a scenario and adds the player list — who's playing, and how players
map onto locations in that scenario. Splitting scenario from game config keeps the
world definition reusable while the game config carries the per-match specifics.
A single-player game is just a one-entry player list.

### Per-turn artifacts

Written once, never overwritten:

- **Global state file** — the complete world after a turn is processed. Everything
  the server side needs to recreate the world and run the next turn; no order
  history required. This is what today's notebook holds as a state file.
- **Turn orders file, per player** — dropped by the client when a player submits.
  Lives at a path keyed by game / player / turn, so existence checks answer "who
  has submitted."
- **Replay file, per player** — written by the Lambda. Self-contained: the world
  topology to display plus the events of the turn (and the orders that shaped
  them), so the client can render one player's view without fetching anything
  else. Written per-player even where identical today, so per-player views (fog of
  war) later become a change to what the Lambda writes, not a client change.

Because state files are distinct per turn and never overwritten, old global state
is always retrievable by turn, and a player can replay any turn — or the whole
game from the start — as many times as they like.

---

## 4. Backend: the cron Lambda

One Lambda, bundling `sim/` alongside the handler. Per scheduled run:

1. For each active game, read the game config and determine the current turn.
2. Check submitted turn files against the config's player list.
3. If anyone's missing, do nothing.
4. If everyone's in, process: read the previous global state and the turn files,
   run the turn through `sim`, write a new global state file and a per-player
   replay file.

**Missing players.** For now, wait indefinitely — process only when all players
have submitted, even if their turn is empty. The deferred refinement adds a
deadline after which absent players are skipped. Because orders are policy and
priorities persist, a skipped player's world simply keeps running its last policy,
which is a reasonable default rather than a stopgap.

**Idempotency.** A turn's state file existing means it's already processed; skip
it. Overlapping cron runs must not double-process.

**Serialization** of world state to and from JSON belongs in the backend, not in
`sim/` — that boundary keeps the notebook's import surface unchanged.

---

## 5. Client

Single HTML page, vanilla JS, no build step. Amplify (or the Cognito JS SDK) for
auth. A graph library for the DAG view.

### Bootstrap

Two fields at the top — **game ID** and **player ID** — prepopulated if already
known. No modal, no lobby. During early development these can be trusted as typed:
Cognito supplies real identity, but nothing yet enforces that the typed player ID
matches the authenticated user, and that's fine while the player set is "me and a
friend." A player-overview across games is a later addition (list games, read each
config, filter by player) — deliberately unscalable.

### World view

The DAG — locations and connections, nodes labeled with their non-zero resources —
ported from the notebook's `draw_world`. The notebook currently conflates "current
state" and "what happened"; the client separates them: the graph shows state, the
table below shows events. Everyone sees everything for now; the per-player replay
carries the topology anyway, so fog of war later is a change to what the Lambda
writes.

### Order entry — collapsing unspecified nudges

A turn is where player intent folds in by **collapsing the turn's unspecified
nudges**. The turn result hands back the set of nudges left unspecified at the end
of the processed turn; the interface lists them and, for each, lets the player
choose how it resolves — a dropdown per nudge. For the MVP the dropdown offers the
available transforms; selecting one for each unspecified nudge, then clicking
submit, *is* the whole turn. Changing nothing submits an empty turn.

*(A deferred refinement: the scenario config lists a per-location subset of
player-relevant transforms, so the dropdown doesn't waste the player's attention on
things like storage recipes. Not needed for the first build.)*

The exact shape of a nudge and what collapsing one produces gets wired up in Claude
Code against the current `sim` API — this document fixes the interaction model, not
the call signatures.

### Turn results

A table of the turn's events — location, transform, count. Unfiltered for now: show
everything that happened, not just the player's own actions. Seeing the whole
world's activity is more informative during development; per-player filtering is a
later refinement.

### Submit and refresh

Submit writes the orders file directly to S3 with the Cognito credentials. To pick
up results, the client polls for the next turn's state, or the user just reloads —
reload is genuinely fine to start. An optional development affordance: a "process
turn now" button so testing doesn't wait on the cron.

---

## 6. Auth and access

**Cognito** provides both user identity and, via an identity pool, temporary
AWS credentials scoped by an IAM role so the client can read the bucket and write
its own turn files. Kept loose for the MVP; per-player write scoping and tighter
policies come later. The Lambda has its own role with broader bucket access. The
bucket needs CORS allowing the client's origin (localhost in development).

---

## 7. Build order

1. **World-state serialization round-trip**, with a test that it preserves state
   exactly. Nothing works if this is subtly wrong, and it needs no AWS.
2. **Turn processor against local files** — seed a game directory by hand, run it,
   check the outputs. Still no AWS. This is where the real correctness risk lives.
3. **Bucket + IAM + Cognito**, and a client that only authenticates and reads the
   initial state. Prove the auth path before building UI on it.
4. **Client read path** — graph view and events table from a replay file.
5. **Client write path** — nudge-collapsing order entry, writing to S3.
6. **Deploy the processor as a Lambda** on a cron.
7. **Two browsers, two players, one game** — the actual goal.

Keep storage access behind one small boundary so a later move (DynamoDB, or local
files for testing) touches one place. A local-filesystem storage backend also lets
the whole turn processor run in tests without AWS.

---

## 8. Deferred

Recorded so they aren't rediscovered as surprises:

- Turn deadlines and skipping absent players.
- Fog of war (per-player topology in replays).
- Player-relevant transform subsets in the scenario config, to trim the nudge
  dropdowns.
- Player-scoped IAM write policies; enforcing typed player ID against Cognito
  identity.
- Player overview across games; Cognito user metadata for game membership.
- Push / websockets instead of polling or reload.
- Per-player event filtering in the results table.
- DynamoDB, if and when freeform JSON stops paying for itself.
- In-client scrubbing and re-watching of turns — the durable, immutable per-turn
  artifacts already support it.
