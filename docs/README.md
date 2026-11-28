# OpenCode Go Model Optimizer — Latest Tier Selections

This file is populated in CI by `scripts/render_optimizer_issue.py` from the Pareto-only `select --format json --explain --top-n 3` output during each optimizer run. When Artificial Analysis cannot be refreshed, a warning banner shows the cached intelligence timestamp and the failure reason.

```mermaid
flowchart LR
    CI["Scheduled CI (run-optimizer.yml)"] --> FETCH["Ingest Catalog & AA Benchmarks"]
    FETCH --> OPT["Compute Pareto Tier Selections"]
    OPT --> RENDER["scripts/render_optimizer_issue.py"]
    RENDER --> TIERS["docs/README.md (Latest Tier Selections)"]
    RENDER --> CHARTS["docs/analysis.md (Live Pareto & Catalog)"]
    RENDER --> DATA["docs/data.md (All Models)"]
    RENDER --> ARTIFACT["Upload docs-site Artifact"]
    ARTIFACT --> DOWNLOAD["publish-pages.yml: Download docs-site Artifact"]
    DOWNLOAD --> PAGES["Deploy to Docsify GitHub Pages"]
```
