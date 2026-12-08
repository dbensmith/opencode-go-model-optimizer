# OpenCode Go Model Optimizer

Pareto-efficient `heavy`, `balanced`, `light` and `free` model picks for every OpenCode Go plan.

The optimizer reads the live OpenCode Go catalogue and Artificial Analysis benchmarks, keeps the
Pareto frontier of quality against quota burn, and publishes the result as stable JSON. Reading
the picks needs no account, install or API key.

To run it yourself, start with [Getting started](getting-started.md).

## What is published

`select.json` is the consumer contract: one document keyed by plan, with the pick for each tier.
`rank.json`, `models.json`, the per-plan aliases and the normalized snapshot sit beside it. The
[data page](data.md) indexes every artifact and explains where each number comes from.

## Latest run

- [Pareto analysis & catalogue](analysis.md)
- [All models & data](data.md)

Each generated page carries the run's provenance timestamps. When Artificial Analysis data is
stale, the pages say so instead of presenting old rankings as fresh.
