# Disease — design note

*Status: exploratory. Nothing here is committed. Assumes the single-use-token /
row-priority model and tag-scoped input sets from `DESIGN-CHANGES-single-use.md`.*

---

## 1. What disease has to earn

Every other force in the design rewards concentration: dense settlement gives
efficient nutrient cycling (GDD §4), shared pools, shorter transport chains.
Nothing currently pushes back.

**Disease's only non-redundant job is to be the cost of concentration** — the
thing that gives population density an optimum instead of a monotone. If it is
just a second way to lose people, it duplicates starvation and is not worth the
resource vocabulary.

**Tension with the GDD:** §4 explicitly *de-emphasises* disease outbreak as an
unpredictable shock in favour of culturally-driven dynamics. Disease-as-shock is
the version already rejected. What is described here is disease as a
waste-and-density feedback loop — a bucket-1 (cultural/systemic) mechanic that
happens to share a name with the bucket-3 one.

---

## 2. Density is already expressible — via row count

The strongest fit with the current engine. Under single-use tokens each row
consumes at most one token, so **a location's priority-list length is its
capacity**, implicitly. Shape:

```
[work rows ...]
[survival rows]        × housing capacity
[crowded_survival]     × overflow
```

with

```
crowded_survival: person + food + air -> person + waste + pathogen
```

Surplus population past the clean-survival rows falls through to a recipe that
keeps them alive but sheds pathogen. **Crowding is spelled as "running out of
good rows."** No ratios, no density coefficient, no RNG.

This matters because the engine's `min()` firing semantics are Leontief:
**mass-action (S×I) contagion is not expressible** and should not be attempted.

**General principle:** you cannot say "30% recover," but you can say "there are
6 clinic rows and 20 sick people." *Rationing a scarce row or catalyst is how
this engine spells probability* — deterministically, preserving replay.

---

## 3. Contagion and burnout

```
infect: person + N pathogen -> sick_person + M pathogen
```

- R₀ = M/N, tunable in integers.
- Integer floor gives a **free extinction threshold**: below N pathogen the
  outbreak is arithmetically over.
- Universal decay is a gift here. If `pathogen -> pathogen` is *not* authored, a
  pathogen has no persistence path except active infection or a reservoir
  deliberately created. **The reservoir is the entire design surface.**

### Transport

- Contagion draws from the **symmetric `nearby` set**, not a directional tag —
  disease is osmotic, trade is directional.
- Pathogen can *also* hitchhike on directional transport rows, exactly as
  cultural resources do. Same mechanism, opposite sign: **the trade network is
  the epidemic network.**

---

## 4. Waste tie-in — put sanitation on labour, not energy

Waste → pathogen is the right reservoir. But the axis matters.

Energy is already the single point of failure in `simple-world` (ISSUES #1: an
energy dip cascades into starvation two turns later). If sanitation is
`waste + energy -> fertilizer`, one energy dip causes starvation *and* an
epidemic — sharpening an existing knife-edge rather than adding a dimension.

**Preferred:**

```
sanitation: waste + person + food + air -> person + fertilizer
```

Disease now competes with farming for **rows**, i.e. for the one lever the
player actually has. "How many people do I assign to not dying" becomes a
decision rather than a consequence of the energy budget.

---

## 5. Known problems

### 5.1 Timers are not expressible
Incubation, infectious period, waning immunity — each turn of duration costs a
distinct resource (`exposed → sick → recovering → immune → person`). Tolerable
for 1–2 latency stages, ugly beyond, and it multiplies per disease.
**Budget for exactly one disease with at most one latency stage in v0.**

### 5.2 Loader-invariant hole
The planned invariant — *any transform emitting a person must also consume that
person's metabolic inputs* — is dodged by `infect`, which emits `sick_person`,
a distinct resource. Either the invariant needs a notion of **person-class
tokens**, or sick people get free immortality until something explicitly kills
them. **File before writing any transforms.**

### 5.3 Births are a prerequisite
Without a growth transform, "excess people" can only come from scenario
authoring. Density becomes a fixed parameter the player cannot move, and disease
has nothing to regulate. **The density story presupposes a population that can
overshoot** — a bigger design question than disease itself, and a blocker for
§2.

---

## 6. Open questions

- Is `sick_person` person-class for invariant purposes, for aggregation, for
  political weight? (Do sick people vote?)
- Does the priority list grow with population, or is finite list length itself
  the hard population cap? §2 leans on the latter; needs a decision.
- Recovery vs. lingering-and-shedding compete for the same `sick_person` pool by
  row order. Is medicine/clinic a catalyst, a row count, or both?
- Does immunity exist at all in v0? (See 5.1 — probably not.)
- Interaction with ISSUES #2: upstream locations drain to zero each turn under
  current eval order, so an upstream pathogen reservoir is impossible today.

---

## 7. Build order, if pursued

1. Births (§5.3) — otherwise §2 cannot be demonstrated.
2. Person-class notion in the loader invariant (§5.2).
3. `waste` + `sanitation` on the labour axis (§4), no pathogen yet. Proves the
   row-competition tradeoff on its own.
4. `pathogen` + `infect` + `crowded_survival` (§2, §3).
5. Only then consider latency, immunity, or a second disease.
