// Node tests for client/talk.js (the voice-turn dialogue). Run: node tests/talk.test.js
const assert = require("assert");
const T = require("../client/talk.js");

const arky = {
  places: [{ id: "hall", nudges: 1 }, { id: "garden", nudges: 2 }],
  allPlaces: ["hall", "out_lane", "garden", "in_lane"],
  transforms: ["walk_out", "harvest", "grow", "photosynthesis", "keep_plant", "birth", "survival", "pantry", "keep_air"],
  stackOf: { hall: ["birth", "survival", "pantry"], garden: ["harvest", "grow", "keep_plant"] },
  recipe: { grow: "plant → 2 plant" },
};
let r, s;

// one breath: transform and place together
s = T.start(arky).state;
r = T.step(s, arky, ["grow at the garden"]);
assert.deepStrictEqual(r.order, { location: "garden", transform: "grow" });
assert.match(r.say[0], /grow at garden: plant → 2 plant\. Queued\./);
// garden still holds one, so we stay there: a bare transform queues at the garden
r = T.step(r.state, arky, ["keep plant"]);
assert.deepStrictEqual(r.order, { location: "garden", transform: "keep_plant" });

// place first, then transform; recognizer alternatives are tried in order
s = T.start(arky).state;
r = T.step(s, arky, ["hall"]);
assert.strictEqual(r.state.phase, "transform");
r = T.step(r.state, arky, ["mirth", "birth"]);
assert.deepStrictEqual(r.order, { location: "hall", transform: "birth" });

// word forms: "growing", plural
s = T.start(arky).state;
assert.deepStrictEqual(T.step(s, arky, "more growing in the garden").order, { location: "garden", transform: "grow" });

// a transform with no place asks where, then takes the place
r = T.step(s, arky, "survival");
assert.strictEqual(r.order, undefined);
r = T.step(r.state, arky, "the hall");
assert.deepStrictEqual(r.order, { location: "hall", transform: "survival" });

// ambiguity: "keep" could be keep_plant or keep_air
r = T.step({ phase: "transform", place: "garden", misses: 0 }, arky, "keep");
assert.strictEqual(r.order, undefined);
assert.match(r.say[0], /keep plant and keep air/);

// two misses at a place read a numbered list, own stack first; a number picks
r = T.step({ phase: "transform", place: "garden", misses: 0 }, arky, "flibbertigibbet");
r = T.step(r.state, arky, "wibble");
assert.strictEqual(r.state.phase, "list");
assert.match(r.say[1], /^1, harvest\. 2, grow\. 3, keep plant\./);
assert.deepStrictEqual(T.step(r.state, arky, "number two").order, { location: "garden", transform: "grow" });

// a room with no nudge is explained
r = T.step(T.start(arky).state, arky, "out lane");
assert.match(r.say[0], /^out lane has no nudge to spend/);

// commands
assert.strictEqual(T.step(s, arky, "end turn").action, "end");
assert.strictEqual(T.step(s, arky, "undo").action, "undo");
assert.strictEqual(T.step(s, arky, ["stop listening"]).action, "stop");
assert.strictEqual(T.step(s, arky, "what happened").action, "recap");

// grid rooms said as letters and numbers
const mess = { places: [{ id: "B2", nudges: 1 }, { id: "D7", nudges: 1 }], allPlaces: ["B2", "D7", "C3"],
  transforms: ["grow", "harvest", "keep_plant", "carry_food"], stackOf: {}, recipe: {} };
assert.deepStrictEqual(T.step(T.start(mess).state, mess, "grow at bee two").order, { location: "B2", transform: "grow" });
assert.deepStrictEqual(T.step(T.start(mess).state, mess, "grow in D7").order, { location: "D7", transform: "grow" });
assert.deepStrictEqual(T.step(T.start(mess).state, mess, "grow at dee seven").order, { location: "D7", transform: "grow" });
assert.match(T.step(T.start(mess).state, mess, "grow at see three").say[0], /^c 3 has no nudge/);

console.log("talk.js: all checks passed");
