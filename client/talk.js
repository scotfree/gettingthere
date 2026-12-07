// Voice turns: the dialogue for spending nudges by voice. Pure: no DOM, no speech.
//
// The page builds a context each step (which rooms hold unspent nudges, which
// transforms exist, what each room already runs) and passes what the recognizer
// heard (several guesses, best first). talkStep returns what to say next and what
// to do: queue an order, undo, end the turn, or stop.
//
//   talkStep(state, ctx, heard) -> { state, say: [lines], order?, action? }
//     ctx   = { places: [{ id, nudges }], transforms: [name], stackOf: { id: [name] },
//               recipe: { name: "plant → 2 plant" } }
//     heard = [string] (recognizer alternatives) or a string
//     action: "undo" | "end" | "stop" | "recap" | null
//
// Phases: "place" (where?), "transform" (what, at a chosen place), "list" (a numbered
// list was read; take a name or a number). A first utterance may name both
// ("grow at the garden"), which queues straight away. Loaded by index.html as a
// plain script (globalThis.GTTalk) and by tests under Node (module.exports).
(function () {
  const COMMANDS = {
    end: ["end turn", "end the turn", "next turn", "finish turn", "submit", "thats all", "that is all", "done", "im done", "go"],
    undo: ["undo", "undo that", "take that back", "scratch that", "remove that", "cancel that"],
    stop: ["stop", "quiet", "be quiet", "stop listening", "goodbye", "never mind", "nevermind", "pause"],
    repeat: ["repeat", "say that again", "again", "what", "pardon", "come again"],
    list: ["list", "options", "what are my options", "what are the options", "list them", "read them", "which ones", "what can i do", "help"],
    places: ["where", "which places", "which rooms", "where are my nudges", "nudges", "where can i nudge"],
    recap: ["what happened", "recap", "report", "status", "read the log", "summary"],
    back: ["back", "go back", "different place", "somewhere else", "change place"],
  };
  const NUMBER_WORDS = { one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10,
    eleven: 11, twelve: 12, thirteen: 13, fourteen: 14, fifteen: 15, sixteen: 16, seventeen: 17, eighteen: 18,
    nineteen: 19, twenty: 20, first: 1, second: 2, third: 3, fourth: 4, fifth: 5, sixth: 6, seventh: 7, eighth: 8,
    ninth: 9, tenth: 10 };
  // what recognizers write for spoken letters (grid rooms like "B2" are said "bee two")
  const LETTERS = { ay: "a", eh: "a", bee: "b", be: "b", see: "c", sea: "c", cee: "c", dee: "d", ee: "e",
    ef: "f", eff: "f", gee: "g", jee: "g", aitch: "h", age: "h", eye: "i", aye: "i", jay: "j" };
  const SOUNDALIKES = { won: "1", to: "2", too: "2", for: "4", fore: "4", ate: "8", tree: "3", free: "3" };
  const FILLER = new Set(["the", "a", "an", "at", "in", "on", "to", "please", "um", "uh", "let", "lets", "us", "i",
    "want", "would", "like", "do", "some", "more", "nudge", "add", "insert", "put", "row", "of", "and", "there", "here",
    "room", "okay", "ok", "so", "now", "number", "choice", "option"]);

  function normalize(text) {
    return String(text ?? "").toLowerCase().replace(/[’']/g, "").replace(/_/g, " ")
      .replace(/([a-z])(\d)/g, "$1 $2").replace(/(\d)([a-z])/g, "$1 $2")
      .replace(/[^a-z0-9\s]/g, " ").replace(/\s+/g, " ").trim();
  }
  // words as said, with number words as digits and spelled letters as letters
  function tokens(text) {
    const ws = normalize(text).split(" ").filter(Boolean);
    return ws.map((w, i) => {
      if (NUMBER_WORDS[w]) return String(NUMBER_WORDS[w]);
      if (LETTERS[w] && i + 1 < ws.length && (/^\d+$/.test(ws[i + 1]) || NUMBER_WORDS[ws[i + 1]] || SOUNDALIKES[ws[i + 1]])) return LETTERS[w];
      if (SOUNDALIKES[w] && i > 0 && /^[a-j]$/.test(LETTERS[ws[i - 1]] || ws[i - 1])) return SOUNDALIKES[w];
      return w;
    });
  }
  const isCommand = (text, key) => COMMANDS[key].includes(normalize(text));

  function editDistance(a, b) {
    const row = Array.from({ length: b.length + 1 }, (_, i) => i);
    for (let i = 1; i <= a.length; i++) {
      let prev = row[0]; row[0] = i;
      for (let j = 1; j <= b.length; j++) {
        const tmp = row[j];
        row[j] = Math.min(row[j] + 1, row[j - 1] + 1, prev + (a[i - 1] === b[j - 1] ? 0 : 1));
        prev = tmp;
      }
    }
    return row[b.length];
  }
  // "growing" ~ "grow", "harvests" ~ "harvest", one slip allowed on long words
  function wordsMatch(heard, wanted) {
    if (heard === wanted) return true;
    if (/^\d+$/.test(wanted) || /^\d+$/.test(heard) || wanted.length < 3) return false;
    const stem = w => w.replace(/(ing|ed|es|s)$/, "");
    if (stem(heard) === stem(wanted)) return true;
    if (wanted.length >= 4 && heard.startsWith(wanted)) return true;
    return wanted.length >= 6 && editDistance(heard, wanted) <= 1;
  }
  // every candidate whose words all appear, in order, in what was heard; longest names win
  function findAll(heardTokens, names) {
    const hits = [];
    for (const name of names) {
      const want = tokens(name);
      let i = 0, used = [];
      for (const w of want) {
        while (i < heardTokens.length && !wordsMatch(heardTokens[i], w)) i++;
        if (i >= heardTokens.length) { used = null; break; }
        used.push(i++);
      }
      if (used) hits.push({ name, used, size: want.length });
    }
    if (!hits.length) return [];
    const best = Math.max(...hits.map(h => h.size));
    return hits.filter(h => h.size === best);
  }
  // names that contain every content word heard ("keep" -> keep_plant, keep_air)
  function partial(heardTokens, names) {
    const content = heardTokens.filter(w => !FILLER.has(w));
    if (!content.length) return [];
    return names.filter(n => { const ws = tokens(n); return content.every(c => ws.some(w => wordsMatch(c, w))); })
      .map(name => ({ name, used: [], size: 0 }));
  }
  function numberIn(heardTokens) {
    const ds = heardTokens.filter(w => /^\d+$/.test(w));
    return ds.length === 1 ? Number(ds[0]) : null;
  }
  const said = id => normalize(id);
  const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
  const listing = xs => xs.length < 2 ? xs.join("") : `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}`;

  // Which transforms to offer when listing at a place: what it already runs first.
  function optionsAt(ctx, place) {
    const own = [...new Set(ctx.stackOf[place] || [])];
    return own.concat(ctx.transforms.filter(t => !own.includes(t)));
  }

  function placesLine(ctx, max = 6) {
    const ps = ctx.places.filter(p => p.nudges > 0);
    if (!ps.length) return "You have no nudges left to spend. Say end turn.";
    const total = ps.reduce((a, p) => a + p.nudges, 0);
    if (ps.length === 1) return `You have ${plural(total, "nudge", "nudges")} at ${said(ps[0].id)}. Say what it should do, or end turn.`;
    const names = ps.slice(0, max).map(p => said(p.id) + (p.nudges > 1 ? ` (${p.nudges})` : ""));
    const more = ps.length > max ? `, and ${plural(ps.length - max, "more room", "more rooms")}` : "";
    return `You have ${plural(total, "nudge", "nudges")} in ${ps.length} rooms: ${listing(names)}${more}. Say a room, or a nudge and a room, or end turn.`;
  }

  function start(ctx) { return { state: { phase: "place", place: null, misses: 0, last: [placesLine(ctx)] }, say: [placesLine(ctx)] }; }

  function queued(ctx, place, transform, state) {
    const left = (ctx.places.find(p => p.id === place)?.nudges || 1) - 1;
    const recipe = ctx.recipe[transform] ? `: ${ctx.recipe[transform]}` : "";
    const say = [`${said(transform)} at ${said(place)}${recipe}. Queued.`];
    const others = ctx.places.filter(p => p.nudges > 0 && p.id !== place).reduce((a, p) => a + p.nudges, 0) + left;
    say.push(others ? `${plural(others, "nudge", "nudges")} left. Another, or end turn?` : "That was your last nudge. Say end turn, or undo.");
    const next = { phase: left > 0 ? "transform" : "place", place: left > 0 ? place : null, misses: 0, last: say };
    return { state: next, say, order: { location: place, transform } };
  }

  function step(state, ctx, heard) {
    const guesses = (Array.isArray(heard) ? heard : [heard]).filter(h => normalize(h));
    if (!guesses.length) return { state, say: ["I didn't catch that."], action: null };
    const avail = ctx.places.filter(p => p.nudges > 0).map(p => p.id);
    // commands first, in any guess
    for (const g of guesses) {
      if (isCommand(g, "end")) return { state: { ...state, phase: "place", place: null }, say: ["Ending the turn."], action: "end" };
      if (isCommand(g, "undo")) return { state: { ...state, phase: "place", place: null, misses: 0 }, say: [], action: "undo" };
      if (isCommand(g, "stop")) return { state, say: ["Standing by."], action: "stop" };
      if (isCommand(g, "repeat")) return { state, say: state.last || [], action: null };
      if (isCommand(g, "recap")) return { state, say: [], action: "recap" };
      if (isCommand(g, "places") || (isCommand(g, "back") && state.phase !== "place"))
        return { state: { ...state, phase: "place", place: null, misses: 0 }, say: [placesLine(ctx, 12)], action: null };
      if (isCommand(g, "list")) {
        if (state.phase === "place") return { state, say: [placesLine(ctx, 12)], action: null };
        return listAt(state, ctx, state.place);
      }
    }
    // a numbered list was read: a bare number picks from it
    if (state.phase === "list") {
      for (const g of guesses) {
        const n = numberIn(tokens(g));
        const opts = optionsAt(ctx, state.place);
        if (n && n >= 1 && n <= opts.length && tokens(g).length <= 3) return queued(ctx, state.place, opts[n - 1], state);
      }
    }
    // names: transforms anywhere, places among those holding nudges (fall back to all rooms to explain)
    for (const g of guesses) {
      const tk = tokens(g);
      let ts = findAll(tk, ctx.transforms);
      if (!ts.length && !findAll(tk, avail).length) ts = partial(tk, ctx.transforms);
      const usedT = new Set(ts.length === 1 ? ts[0].used : []);
      const rest = tk.filter((_, i) => !usedT.has(i));
      const ps = findAll(rest, avail);
      const place = ps.length === 1 ? ps[0].name : null;
      const transform = ts.length === 1 ? ts[0].name : null;
      if (transform && (place || (state.phase !== "place" && state.place))) return queued(ctx, place || state.place, transform, state);
      if (transform && avail.length === 1) return queued(ctx, avail[0], transform, state);
      const elsewhere = findAll(rest, (ctx.allPlaces || []).filter(p => !avail.includes(p)));
      if (transform && elsewhere.length === 1) {
        const say = [`${said(elsewhere[0].name)} has no nudge to spend. ${placesLine(ctx)}`];
        return { state: { ...state, pending: transform, last: say }, say, action: null };
      }
      if (transform) {
        const say = [`${said(transform)} where? ${placesLine(ctx).replace(/ Say .*$/, "")}`];
        return { state: { phase: "place", place: null, pending: transform, misses: 0, last: say }, say, action: null };
      }
      if (place && state.pending) return queued(ctx, place, state.pending, state);
      if (place) {
        const say = [`${said(place)}. What should it do?`];
        return { state: { phase: "transform", place, misses: 0, last: say }, say, action: null };
      }
      if (ts.length > 1) {
        const say = [`Did you mean ${listing(ts.map(t => said(t.name)))}?`];
        return { state: { ...state, last: say }, say, action: null };
      }
      const anywhere = findAll(tk.filter(w => !FILLER.has(w)), ctx.allPlaces || []);
      if (anywhere.length === 1 && !avail.includes(anywhere[0].name)) {
        const say = [`${said(anywhere[0].name)} has no nudge to spend. ${placesLine(ctx)}`];
        return { state: { ...state, last: say }, say, action: null };
      }
    }
    // missed
    const misses = (state.misses || 0) + 1;
    if (state.phase === "place") {
      const say = misses >= 2 ? [placesLine(ctx, 12)] : ["Which room? " + placesLine(ctx).replace(/^You have /, "You have ")];
      return { state: { ...state, misses, last: say }, say: misses >= 2 ? say : ["I didn't catch a room."], action: null };
    }
    if (misses >= 2) return listAt({ ...state, misses }, ctx, state.place);
    const say = [`I didn't catch a nudge for ${said(state.place)}. Say a transform, or list.`];
    return { state: { ...state, misses, last: say }, say, action: null };
  }

  function listAt(state, ctx, place) {
    const opts = optionsAt(ctx, place);
    const say = [`At ${said(place)} you can nudge:`, opts.map((t, i) => `${i + 1}, ${said(t)}.`).join(" "), "Say a name or a number."];
    return { state: { ...state, phase: "list", place, last: say }, say, action: null };
  }

  const api = { start, step, normalize, tokens, findAll, placesLine, optionsAt, COMMANDS };
  if (typeof module === "object" && module.exports) module.exports = api;
  globalThis.GTTalk = api;
})();
