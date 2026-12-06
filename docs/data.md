# OpenCode Go Model Optimizer — All Data & Other Choices

This file is populated in CI by `scripts/render_optimizer_issue.py` from the Pareto-only `select --explain` and `rank` JSON outputs during each optimizer run. The all-models table lists every catalogue model as selected, eligible but not selected (with a reason), or excluded, and flags those with no AA ranking. A stale-intelligence banner is rendered at the top when applicable.

```mermaid
flowchart LR
    FETCH["Fetch Snapshot (catalogue, docs, models.dev, AA)"] --> DATA["data.md (All Data & Other Choices)"]
    DATA --> RAW["select.json / rank.json / snapshot.json"]
    DATA --> MODELS["models.json (status of every catalogue model)"]
    DATA --> CONSUMER["select.json (all plans, consumer endpoint)"]
    DATA --> PLANS["plans/*.json (per-plan aliases)"]
    DATA --> FREE["free-matrix.json"]
    DATA --> OUTPUT["full-output.txt / fetch-log.txt"]
    DATA --> CHARTS["charts/*.svg"]
    RAW --> PAGES["Deploy to Docsify GitHub Pages"]
    MODELS --> PAGES
    PLANS --> PAGES
    FREE --> PAGES
    OUTPUT --> PAGES
    CHARTS --> PAGES
    CONSUMER --> PAGES
```
