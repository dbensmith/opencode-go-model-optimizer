# How tiers are chosen

The optimizer answers one question: given published OpenCode Go prices, allowances, privacy
flags and Artificial Analysis benchmarks, which models give the most capability for the least
quota burn?

Paid tiers use Pareto analysis only. The free tier pick uses a separate release-recency
heuristic, while free models with AA data also compete for the paid tiers.

## Pipeline

```mermaid
flowchart TD
    A["Classify every model from published data"] --> B["Apply privacy and user filters"]
    B --> C["Compute quality and quota burn"]
    C --> D["Keep the Pareto frontier"]
    D --> E["heavy: top value at 90%+ of best quality"]
    D --> F["balanced: top value at 60%+ of best quality"]
    D --> G["light: lowest burn on the frontier"]
    B --> H["free: newest eligible zero-price model"]
```

## 1. Classify from published data

Only available text models are considered. A model is unavailable only in a terminal
catalogue status (`deprecated`, `retired`, `disabled`); newer lifecycle labels such as `beta`
or `preview` do not hide it. Classification uses published prices and allowances,
never an ID or name suffix:

| Published state | Result |
| --- | --- |
| All published prices are 0, with no monthly allowance | `free` |
| A published allowance exists for the active plan | `paid` |
| A required price is missing or unparseable | Dropped: `price not published` |
| A priced model has no allowance for the active plan | Dropped: `no published allowance for plan X` |
| An allowance is unlimited | Dropped: unlimited allowance |
| A zero-priced model also publishes an allowance | Dropped: catalogue inconsistency |

Status, model type, price and allowance checks run before privacy filters. Preview and
experimental models are included by default; `is_preview` is kept for display and filtering but
does not prevent selection.

## 2. Apply privacy and user filters

The filtered pool is the same for paid and free tiers. A model must pass:

- the active plan's catalogue classification
- `--skip`
- privacy and region rules
- `--min-context` and `--min-output`
- `--max-output-cost` (zero-cost models are exempt)
- `--max-burn`

Privacy defaults block Global-region models and endpoints that train. `--require-zdr` and
`--max-retention-days` fail closed when retention is unknown. See
[Enforce privacy constraints](../how-to/enforce-privacy.md).

## 3. Compute quality

Quality starts with the Artificial Analysis Intelligence Index and the Artificial Analysis
Engineering index:

```text
quality = intelligence_weight * aa_iq + engineering_weight * aa_coding
```

The active profile supplies the weights. If only one index is available, that index is used.
`fast` also scales quality by output speed:

```text
quality *= 0.85 + 0.15 * min(2.0, speed_tps / 100)
```

| Profile | Intelligence | Engineering | Speed scaling |
| --- | --- | --- | --- |
| `general` | 70% | 30% | No |
| `coding` | 40% | 60% | No |
| `reasoning` | 85% | 15% | No |
| `fast` | 70% | 30% | Yes |

```mermaid
xychart-beta
    title "Workload profile weights: intelligence (bar) vs engineering (line)"
    x-axis ["general", "coding", "reasoning", "fast"]
    y-axis "Weight (%)" 0 --> 100
    bar [70, 40, 85, 70]
    line [30, 60, 15, 30]
```

`--weights` overrides the two weights. `--tokens` changes the turn mix separately.

## 4. Compute quota burn

Quota burn is the percentage of the plan's monthly allowance consumed per 1,000 standardized
turns. Lower is better.

| Basis | Calculation |
| --- | --- |
| `estimate` | `1000 / requests_per_month * 100`, scaled by the effective price multiplier. The console request estimate comes from the per-model token profile and the model's token prices |
| `tokens` | `1000 / (allowance / turn_cost) * 100`, using the profile or `--tokens` mix |
| `auto` | `estimate` for `general`; `tokens` when `--tokens` or a non-`general` profile is set |

A model with no request estimate falls back to `tokens`. A zero-cost model has zero burn. A
priced model with no published allowance is dropped earlier, not ranked.

`--price-basis` applies conditional multipliers before burn and cost calculations. The default
`blended` uses a 7-day time-weighted average, which accounts for a promotion that expires soon.
`list` ignores multipliers, `now` uses the multiplier at `--at`, and `worst` uses the highest
multiplier in the next 7 days.

## 5. Keep the Pareto frontier

The optimizer compares quality and burn for every benchmarked model, paid or free:

- Model A **dominates** model B when A has at least as much quality and no more burn, with at
  least one strict improvement.
- Dominated models are removed. Every remaining frontier model has Bidirectional Pareto
  Efficiency (BPE) `1.000`.
- BPE combines burn efficiency against models with at least as much quality and quality
  efficiency against models with no more burn. It is a compact frontier score, not the tier
  selection metric.

Every tier considers models with Artificial Analysis data, paid or free. If none remain, the
command fails instead of using a different ranking method.

## 6. Pick the tier winners

Let `best` be the highest quality on the frontier. The tier rankings are:

| Tier | Ranking rule |
| --- | --- |
| `heavy` | Highest `quality / burn` among frontier models with quality at least 90% of `best` |
| `balanced` | Highest `quality / burn` among frontier models with quality at least 60% of `best` |
| `light` | Lowest burn among frontier models with quality at least 40% of `best`, then highest quality, BPE and speed |

The quality bands are inclusive. If a band is empty, that tier's pool falls back to the full
frontier. Value is `quality / burn`; a zero-burn model with quality has infinite value, so it
outranks paid models in the `heavy` and `balanced` bands rather than trailing them.

`light` has a quality floor as well as `heavy` and `balanced`: a zero-burn model is always the
lowest-burn frontier member, so without it a much weaker free model would win `light` over a
capable paid one.

The allocator then fills `heavy`, `balanced` and `light` in that order, preferring a model not
already claimed. A later tier moves to the next candidate in its ranking rather than duplicate
an earlier pick. Tiers share a model only when every candidate in the later tier's ranking is
already claimed. This avoids manufacturing a distinct but dominated pick.

Tie-breakers:

- `heavy`: value, quality, burn, BPE, speed, release date, model ID
- `balanced`: value, quality, burn, BPE, release date, model ID
- `light`: burn, quality, BPE, speed, release date, model ID

`--top-n N` adds ordered candidates from the tier ranking and then the remaining frontier by
BPE, quality, burn and speed. The primary pick is always first.

## 7. Pick the free tier

The free pool uses the same filtered models as the paid tiers. Eligible models are available chat
models whose published prices are all zero and which publish no monthly allowance. They are
ranked by:

1. release date, newest first
2. context window, largest first
3. model ID

`--prefer free=<model>` overrides the pick, subject to the same filters. If a paid tier already
claimed the free pick, the free tier moves to the next eligible free model so the final picks
stay distinct; an explicit `--prefer free=` is kept as given.

## Worked example

Suppose the frontier has three hypothetical models:

| Model | Quality | Burn (%) | Value |
| --- | --- | --- | --- |
| A | 92 | 4.0 | 23.0 |
| B | 80 | 1.0 | 80.0 |
| C | 70 | 0.5 | 140.0 |

- `best` quality is 92.
- The heavy band is quality ≥ 82.8, so only A is eligible. **Heavy: A.**
- The balanced band is quality ≥ 55.2, so all three are eligible. C has the highest value.
  **Balanced: C.**
- Light takes the lowest-burn unused frontier model. C is already claimed by balanced, so
  **Light: B.**
- If C had not been eligible for balanced, light would take C.

The free tier pick is chosen independently from zero-price models, but free models with AA data
are part of the Pareto comparison and can win `heavy`, `balanced` or `light` too.

## Why there is no second ranking method

A fallback ranking would make the published contract ambiguous: consumers would not know
whether a pick came from benchmarks or from an allowance heuristic. Instead, the optimizer
serves cached AA data with an explicit `aa_stale` marker, and fails when no benchmark data
exists. The published pages show the same stale banner and provenance timestamps.

## See also

- [Choose models for a workload](../how-to/choose-models-for-a-workload.md)
- [Data sources, caching and stale data](data-sources.md)
- [Output formats and JSON contract](../reference/outputs.md)
