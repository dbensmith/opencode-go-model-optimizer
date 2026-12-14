# Domain Pitfalls

**Domain:** Pareto JSON control plane — adding v0.2 capability/health/token-profile signals, published schemas, and live-contract CI to a working system
**Researched:** 2026-12-14
**Confidence:** HIGH (repo-grounded pitfalls verified by inspecting the named files; status-endpoint and capability-source claims live-fetched 2026-12-14; Pydantic v2 facts via Context7)

> Scope note: every pitfall below is about *adding* v0.2 features without breaking the v0.1 invariants — Pareto-only ranking (`engine/pareto.py:evaluate_pareto`, `engine/tiers.py:_rank_paid_tiers`), additive `schema_version: 1` JSON, fail-closed privacy (`engine/criteria.py:privacy_reason`), stale-if-error AA with exit `4` transient / exit `1` hard (`cli.py:main`, `scripts/pareto_check.py`), publish-only-on-success Pages deploys (`.github/workflows/run-optimizer.yml` + `publish-pages.yml`), `SNAPSHOT_SCHEMA_VERSION=4` (`ingest/models.py:19`), and strict snapshot validation (`ingest/snapshot.py:_validate_snapshot_payload`). Roadmap phases are named, not numbered, since ROADMAP.md does not exist yet: **Capability** (metadata + `--require-*` gates), **Health** (status ingestion + exclusion filters), **Token** (presets + `requests_per_week`), **Schema** (published JSON Schemas + CI contract tests), **ZDR** (free-matrix ZDR fields + jq recipes), **Live CI** (live-contract hardening).

## Critical Pitfalls

### Pitfall 1: Silent BPE contamination by health (or capability) signals

**What goes wrong:**
A v0.2 signal that is supposed to be an orthogonal filter/metadata field quietly changes Pareto scores, tier picks, or tie-break order — e.g. a degraded model gets a lower BPE, or an outage model disappears from the frontier denominators for *everyone*, even without `--exclude-outage`. The published `select.json` still looks plausible; nobody notices the ranking method changed.

**Why it happens:**
This repo has three easy contamination paths, all pre-wired:
- **The `tps` collision (most likely trap).** `NormalizedModel.speed_tps` is an Artificial Analysis field (`ingest/snapshot.py:129-130`: `m.speed_tps = bench.get("tps")` from AA `performance_v3.mean_output_tokens_per_second`), and the `fast` workload profile scales quality by it (`engine/pareto.py:118-119`). The status API's per-model `speed: {ttft, tps}` is a *live measured* tokens/sec. If status ingestion merges into the same field (it is the obvious place to put it), `effective_quality` → BPE → every paid tier changes, and `rank.json`/`models.json` show a "speed" that is no longer AA's.
- **Filtering in the wrong layer.** `_pareto_rank_key` / `_rank_paid_tiers` sort by BPE/quality/burn with `speed_tps` and recency tie-tails (`engine/tiers.py:141-159,199-206`). Adding health as a tie-break, a quality multiplier, or a post-hoc demotion in tier picking contaminates ordering. Conversely, applying a health exclusion *after* `evaluate_pareto` (in `_pick_paid_tiers`) leaves the excluded model inside the frontier computation (`min_burn_at_q` / `max_q_at_burn` in `pareto.py:167-220`), so the remaining models' BPEs still shift — `select` and `rank` then disagree about the same pool.
- **"Helpful" defaults.** Wiring `--exclude-outage` on by default, or treating health as a `SelectionCriteria` field that `_apply_filters` always applies, changes the default published picks with no flag in `settings` to explain why.

**Consequences:** The core value proposition ("Pareto over AA benchmarks is the *only* ranking method", PROJECT.md) is violated silently; `diff` shows unexplained tier churn every 2 hours as health flips; consumers cannot reproduce picks from `select.json` because BPE no longer derives from published AA metrics.

**How to avoid:**
- Store health in a *separate* typed object (e.g. `health: ModelHealth | None`) that `engine/pareto.py`, `engine/tiers.py` ranking keys, `effective_quality`, and `compute_burn_pct` never read. Health may only be (a) emitted as metadata, or (b) consumed by an opt-in filter in `engine/criteria.py` alongside `privacy_reason` (i.e. in `_apply_filters`, *before* `evaluate_pareto`, so frontier denominators and `rank` agree).
- Never write status `speed.tps`/`ttft` into `speed_tps`. If live speed is published, name it inside the health object (`health.ttft_ms`, `health.tps`) and keep it out of `PROFILE_SPECS["fast"]`.
- Add a regression test with a shuffled health payload: same snapshot + health permuted/removed ⇒ identical `bpe`, `is_pareto`, tiers, and rank order. Add a second test: `--exclude-outage` changes picks only by *removing* the model, and BPEs of survivors equal a run where the model was `--skip`-ped (`skip_models` already flows through `filter_benchmarked_models`).
- Record the active health filter in `settings_payload` (`formatters/select.py:121-140`) next to `require_zdr`, so published output explains itself.

**Warning signs:**
- Any diff touching `pareto.py`, `effective_quality`, `compute_burn_pct`, `_pareto_rank_key`, or `speed_tps` in the Health/Capability phases.
- Tier picks change between two runs whose *only* difference is the status payload; `diff` tier changes with no AA/catalogue change; a model's BPE moves while its `aa_iq`/burn are unchanged in `rank.json`.

**Phase to address:** Health (design constraint + regression test in the same phase that introduces ingestion); Capability (same orthogonality test for capability fields).

---

### Pitfall 2: Wrong status URL — `opencode.ai/api/status` does not exist

**What goes wrong:**
Ingestion is built against `https://opencode.ai/api/status` (the host named in the milestone brief), every fetch returns the Docsify-style 404 HTML page, `get_json` raises, and — depending on error handling — either the whole snapshot fetch fails or health is silently always empty. The feature "works" in code review and never works live.

**Why it happens:**
The brief/PROJECT.md say "unauthenticated OpenCode status API (`GET https://opencode.ai/api/status`)", which reads authoritative. Verified live on 2026-12-14: `GET https://opencode.ai/api/status` → **404 `text/html`** (the site's not-found page), while `GET https://status.opencode.ai/api/status` → **200 `application/json`** (~90 KB). The status page FAQ states: "GET /api/status returns current status, incidents, and the last week's history … No authentication is required" — relative to `status.opencode.ai`. The homepage likewise links "Status → https://status.opencode.ai".

**Consequences:** If the wrong URL is fed through `ingest/http.py:get_json`, `response.raise_for_status()` raises `HTTPStatusError`; inside `_fetch_and_build_snapshot`'s ThreadPool (`ingest/snapshot.py:474-497`) that re-raises from `fut_*.result()`, aborting the entire snapshot (see Pitfall 10). If instead it is swallowed, `health` is permanently `unknown` and the phase ships dead code with passing offline tests (fixtures hide it).

**How to avoid:**
- Use `https://status.opencode.ai/api/status` as the constant, with a comment citing the status-page FAQ. Treat any non-JSON/404 response as "status unavailable", never as data.
- Probe the endpoint shape once in the Live CI phase (structural assertions only: top-level `status`, `components[]`, epoch-ms timestamps — see Pitfall 8), so a host/path move fails loudly in CI rather than silently in production.
- Fetch through `ingest/http.py:client_scope` (10 s timeout + `User-Agent: opencode-go-model-optimizer/<version>`). One unauthenticated probe with Python's default urllib UA returned 403 in this environment while curl/httpx-style UAs returned 200 — do not hand-roll a bare `httpx.Client()`/`urllib` for this endpoint.

**Warning signs:** `health.fetched_at` is always null in published output; `sources` provenance has no status entry; offline tests pass but a manual `fetch` on a clean checkout shows no health data.

**Phase to address:** Health (URL constant before any parser work); Live CI (shape probe).

---

### Pitfall 3: Status model-ID mapping errors — only ~6 models per plan are monitored, the rest are *unknown*, not down

**What goes wrong:**
The status feed's per-model breakdowns are matched to catalogue models by fuzzy name/id similarity, or absence from the breakdown is treated as "outage"/"degraded". Unmonitored models get penalized or excluded; monitored-but-renamed models show `unknown` forever; PAYG/Zen models leak into Go health.

**Why it happens:**
Verified live 2026-12-14 against both endpoints. The status FAQ: *"Each plan's status follows its six most-used models over the past week, not counting the free models Go offers."* The payload confirms it exactly: components `go`, `payg`, `free` each carry a `breakdown` of **exactly 6** models (e.g. `go`: `deepseek-v4.1-flash`, `glm-5.3`, `glm-5.3-flash`, `hy4-flash`, `mimo-v2.6-flash`, `muse-spark-1.3-contributor`). Cross-checking those IDs against the Go catalogue (`/inference/go/v1/models`, 37 models) and models.dev (49):
- `go` breakdown: 6/6 IDs exist verbatim in the catalogue — today.
- `payg` breakdown: `claude-opus-5-5`, `claude-sonnet-5-5`, `jev-1.13` are **not Go catalogue models at all** (Zen PAYG); catalogue has `jev-1.14` — version drift already visible.
- `free` breakdown: `big-pickle`, `deepseek-v4.1-flash-free`, `hy4-flash-free`, `mimo-v2.6-flash-free` are **not catalogue IDs** (only `muse-ember-1.1-free`, `subq-savant-1.4-free` match). The `*-free` suffix families do not strip-match safely.
- Overlapping IDs (`deepseek-v4.1-flash` in both `go` and `payg`) can carry *different* status/speed per plan component.
- The monitored six **rotate weekly** (most-used over the past week), so a model entering/leaving the breakdown is normal churn, not an incident.

This repo's matching culture makes fuzzy matching tempting — AA matchinglayers many normalized-key fallbacks (`ingest/artificial_analysis.py:_model_aa_lookup_keys`, `_aa_index_keys`) and docs/models.dev matching uses `norm_name` (`ingest/snapshot.py:88-114`, `ingest/models_dev.py:36-67`). Those fallbacks exist because AA/catalogue IDs genuinely diverge; applying the same machinery to status IDs will produce confident wrong matches (e.g. stripping `-free` or date codes conflates distinct catalogue entries, cf. the careful exact-first ordering in `_model_aa_lookup_keys`).

**Consequences:** `--exclude-outage` excludes healthy unmonitored models or fails to exclude monitored ones; published `health` claims outage for models upstream never claimed to monitor; `models.json` audit table contradicts the status page.

**How to avoid:**
- Map by **exact `NormalizedModel.id` equality against the `go` component breakdown only** (the Go catalogue is what this optimizer publishes; `payg`/`free` breakdowns are out of scope for paid Go models and must not be merged in). No `norm_name`, no suffix stripping, no fuzzy fallback.
- Unmatched ⇒ `health = {state: "unknown", monitored: false}` (distinct from `outage`/`degraded`/`operational`). `--exclude-outage`/`--exclude-degraded` must test `state == "outage"` explicitly, never `state != "operational"`.
- Take *current* per-model state from `components[].breakdown[]`, not from `incidents[]`. Verified payload: `incidents` is a 200-entry history list whose entries carry their own `models[].reason` (including `*-free` IDs and long-resolved events). Reading current state from incidents resurrects hours-old degradations. Incidents/history are provenance context at most; do not persist the 90 KB payload into snapshots (see Pitfall 10).
- Carry the component's `since` (epoch ms) and the payload's `updatedAt`/`stale` into health metadata. The feed itself advertises staleness (`"stale": false` top-level, origin-cached ~15 s per third-party plugin docs — MEDIUM confidence); when `stale` is true, publish it as health staleness, don't silently present it as current.

**Warning signs:** Any `norm_name`/regex/`strip("-free")` in the status matcher; health coverage reports "49/49 monitored"; `--exclude-degraded` empties a tier; a model's health flips `outage → unknown` a week later and a reviewer files it as a regression.

**Phase to address:** Health (mapping rules + coverage invariant test: monitored ⊆ go-breakdown ∩ catalogue, everything else `unknown`).

---

### Pitfall 4: Schema drift on unauthenticated upstream JSON (status feed, and every source it touches)

**What goes wrong:**
Upstream adds/renames a field, introduces a new status/reason enum value, returns `"speed": {}` instead of numbers, or shifts timestamp units (epoch ms vs s) — and the strict parser either raises (killing the run or the snapshot) or, worse, coerces the novelty into a plausible wrong value.

**Why it happens:**
The status payload is explicitly untrusted/public (verified shape, 2026-12-14): top-level `{updatedAt:int-ms, since:int-ms, stale:bool, status:str, components[], incidents[200], notes[], history[]}`; components `{service, status, reason, since, speed{ttft,tps}|{}, breakdown?}`; breakdown entries `{id, status, reason, speed}`. Enum vocabularies observed: status `operational` (page FAQ adds `degraded`, `outage`); reasons `none`, `latency`, plus incident reasons like `errors`/`upstream`/`availability` per third-party plugin docs (MEDIUM confidence). None of this is versioned or contract-frozen upstream — the same is already true of the catalogue (`capabilities`, `modalities` shapes, Pitfall 5) and models.dev.

Pydantic v2 defaults make both failure modes easy (Context7 `/pydantic/pydantic` v2.12.5, `model_config` docs): default `extra="ignore"` silently drops new fields (fine), but a bare `Literal["operational","degraded","outage"]` field *raises* `ValidationError` on the first new upstream value (not fine for a degrade-gracefully signal); non-strict `bool` accepts `"false"`, `0`, `1` (lax coercion of privacy-like truth); non-strict `int` accepts `"123"` and — critically for this repo — `True` (which is why `catalogue.py:_extract_multipliers` and `artificial_analysis.py` explicitly guard `isinstance(v, bool)`).

**Consequences:** Either a hard failure path (snapshot abort / exit 1 — see Pitfall 10) or silent mis-mapping (unknown enum → default `operational`, string `"false"` → `True`), which then feeds `--exclude-*` filters with fabricated data.

**How to avoid:**
- Two-layer parsing, mirroring existing repo patterns (`numbers.py:finite_float/parse_inf_float`, catalogue's `isinstance` guards): a *tolerant* coercion layer that maps anything unrecognized to `unknown`/`None` (unknown status string → `state="unknown"`; non-bool → `None`; missing/non-dict `speed` → `{}`-equivalent `None`s; bool-valued numbers rejected), then a strict internal model on the *normalized* values only.
- Never put a bare upstream `Literal` on the wire boundary. If `Literal` is used internally, the wire validator must pre-map unknown → `"unknown"` (in the allowed set) before validation.
- Use `StrictBool`-equivalent checks (`type(v) is bool`) for every boolean taken from upstream JSON — capabilities and health alike. This repo already learned this for `zdr`/`training` (`catalogue.py:107-111`); repeat it, don't regress to truthiness.
- Bound the payload: cap incidents/history handling (ignore them entirely for current state), cap breakdown size defensively, enforce the `client_scope` 10 s timeout. Validate `updatedAt` is an int in a sane range before converting epoch-ms → ISO; a seconds-vs-ms mixup yields year-1970 or year-57000 timestamps that poison provenance silently.
- Keep status parsing in its own module returning `None`/empty on *any* failure (the `fetch_models_dev` precedent, `ingest/models_dev.py:70-78`), with the failure reason recorded as a warning — never raised into `_fetch_and_build_snapshot`.

**Warning signs:** `ValidationError` (or exit 1) attributable to the status payload in CI; a new upstream reason string (`availability`) appearing in `fetch.log` warnings; health states that are always `operational` even during a public incident on status.opencode.ai.

**Phase to address:** Health (parser design); Capability (same two-layer pattern for catalogue/models.dev capability extraction).

---
### Pitfall 5: Capability key-name mismatches and missing-field fail-open bugs

**What goes wrong:**
Normalized `capabilities {vision, tool_calling, reasoning, structured_output, max_output}` come out all-`None`, all-`False`, or all-`True` — and `--require-vision/--require-tools/--require-reasoning` either exclude everything, exclude nothing, or (worst) let unknown-capability models through. The published `models.json`/`select.json` then assert capabilities upstream never published.

**Why it happens:**
Neither upstream source speaks the normalized vocabulary (verified live 2026-12-14):
- **Go catalogue** (`/inference/go/v1/models`, the primary source `catalogue.py:model_from_dict` currently ignores `capabilities`/`modalities` entirely): `capabilities.tools = {"supported": bool}` (nested dict!), `capabilities.reasoning = {"supported": bool, "effort": [...]}`, `capabilities.structured_output = bool` — **absent on 14/37 models** (only 23 `true`, 0 explicit `false` in the sample). `modalities.input` uses MIME-ish tokens: `"image/jpeg"`, `"image/png"`, …, plus `video/*`, `application/pdf`, `audio/*`.
- **models.dev** (`opencode-go` provider, `ingest/models_dev.py`): flat `tool_call: bool` (singular — not `tools`, not `tool_calling`), `reasoning: bool`, `structured_output` **absent on 20/49**, `attachment: bool`, `modalities.input` short tokens (`"image"`, `"pdf"`, `"video"`).
- Normalized targets (`vision`, `tool_calling`) match **neither** source. A parser written against one source's keys silently yields nothing from the other; a parser written against the target names yields nothing from either.
- Vision has no boolean field anywhere: it must be derived (`any(m.startswith("image") for m in modalities.input)` works for both `image/jpeg` and `image`). Exact-match `== "image"` fails on the primary catalogue source; `attachment` is **not** a vision proxy (37/49 `true` in models.dev, including non-image-only entries); `"pdf"`/`"video"` input does not imply image input in the catalogue's MIME list.
- Source skew biases fail-open: models.dev reports `tool_call: true` and `reasoning: true` for **49/49** models, while the catalogue reports 6/37 `supported: false` for both. Any merge that lets models.dev overwrite an explicit catalogue `false` turns `--require-tools` into a no-op. The repo's own merge idiom is a trap here: `merge_catalogue_metadata` backfills with `if not m.release_date` / `if m.limit.context == 0` (`ingest/snapshot.py:116-121`) — the boolean analogue (`if not m.tool_calling: m.tool_calling = md_value`) overwrites explicit `False`. Privacy merging got this right (`_merge_privacy` only fills `None`, `snapshot.py:142-164`, with the comment "The Go models API is authoritative"); capability merging must copy that discipline, including precedence: **catalogue wins; models.dev only fills `None`; absent-in-both stays `None`**.
- models.dev coverage itself is partial and skewed: 49 models.dev entries vs 37 catalogue models, 18 models.dev-only, 6 catalogue-only (incl. embedding/decision types). `parse_models_dev` also *skips entries whose extracted metadata is empty* (`models_dev.py:59-61`) — capability extraction bolted onto `_extract_metadata` inherits that skip unless empty-capability entries are handled.

**Consequences:** Fail-open `--require-*` gates (the exact bug class `privacy_reason`'s `p.zdr is not True` at `criteria.py:67` exists to prevent), or fail-closed-everything (empty tiers, `--strict` exit 3 in CI). Published capabilities that downstream consumers trust for routing decisions are fabricated from absence.

**How to avoid:**
- One explicit alias table per source, unit-tested per source with recorded-shape fixtures: catalogue `{capabilities.tools.supported, capabilities.reasoning.supported, capabilities.structured_output, modalities.input}`; models.dev `{tool_call, reasoning, structured_output, modalities.input}`; normalized `{tool_calling, reasoning, structured_output, vision}`. Tri-state everywhere: `bool | None`, where `None` = "source did not say". Absent `structured_output` ⇒ `None`, never `False`.
- Mirror `privacy_reason` exactly for gates: in `capability_reason(m, c)`, `if c.require_vision and caps is None or caps.vision is not True: exclude` — i.e. `is not True`, never truthiness, never `getattr(..., True)`. Route the reason through `exclusion_reasons` (`criteria.py:85-97`) so `select --explain`'s `excluded` list and `models.json` name the real cause; update `_preferred_issues` (`cli.py:292-311`, currently privacy-only) so a `--prefer` pinned to a capability-excluded model warns with the capability reason instead of generic "not found".
- Decide the free-tier semantics explicitly: `_apply_filters` is shared by paid and free pools (`tiers.py:52-70`), so `--require-*` will also gate the free tier (consistent with privacy precedent). If that is not intended, it must be a deliberate split in `_prepare_models`, not an accident.
- Live-contract assertion tolerance: do **not** assert "every active model has all capabilities" with the existing `MAX_UNMATCHED = 2` budget (`tests/live/test_contract.py:18`) — catalogue/models.dev skew (18 unmatched) makes that permanently red. Assert structure (types, tri-state) and a coverage *floor* that warns, per Pitfall 8.

**Warning signs:** `--require-tools` changes zero picks while the catalogue publishes `supported: false` models; `structured_output: false` counts ≈ absent counts; capability fields present in `models.json` but all-`None` in `rank.json` (or vice versa — `format_rank_json` uses `model_dump(exclude_none=True)`, `formatters/rank.py:84`, so `None` capabilities vanish from rank but not necessarily from select explanations).

**Phase to address:** Capability (alias table + tri-state + gate pattern copied from privacy, before any formatter work).

---

### Pitfall 6: Snapshot v4→v5 breakage of cached snapshots, published `snapshot.json`, and CI cache keys

**What goes wrong:**
Bumping `SNAPSHOT_SCHEMA_VERSION` 4→5 (reflexively, "we added fields") invalidates every saved v4 snapshot: `diff --old yesterday.json` (the documented workflow, `cli_parser.py:327-335`) hard-fails, local caches are silently skipped, recorded fixtures break, and — if the AA cache prefix is bumped by association — CI loses its benchmark cache for no reason.

**Why it happens:**
Validation is deliberately strict and version-exact (`ingest/snapshot.py:309-338`): `version != SNAPSHOT_SCHEMA_VERSION` raises *before* field checks, and every `NormalizedModel` field must be present in the payload except the `optional = {"privacy", "multipliers"}` frozenset (line 326). Adding a `capabilities` (or `health`) field to `NormalizedModel` without touching that frozenset makes all v4 files fail with "missing …; re-run fetch" even if the version check were relaxed. Hardcoded `== 4` assertions live in `tests/test_ingest.py` (multiple), `tests/test_cli.py:610`; AA cache schema is a *separate* constant (`AA_CACHE_SCHEMA_VERSION = 2`, `artificial_analysis.py:29`) with its own workflow keys (`aa-benchmarks-v2-…` in `run-optimizer.yml` ×3, `pr-ci.yml` ×2, asserted string-wise in `tests/test_docsify_pages.py:300-302`) — three version axes (snapshot / AA cache / ratelimit) that are easy to conflate. Note the asymmetry: `load_cached_snapshot` swallows `ValueError` and falls through to other plans/live fetch (lines 372-375), so a bump degrades local caching *silently*, while `load_snapshot` (file path, used by `diff` and `--snapshot`) raises.

**Consequences:** Broken `diff` across the milestone boundary; every developer's `~/.cache/opencode-go-model-optimizer/snapshot-*.json` ignored once (then rewritten — acceptable) but published `snapshot.json` on Pages suddenly unparseable by anyone's pinned `load_snapshot`; wasted debugging when AA cache misses are misattributed to the snapshot bump.

**How to avoid:**
- Preferred: **stay on v4**. Add new model fields with `None`/empty defaults and add their names to the `optional` frozenset in `_validate_snapshot_payload`, so v4 payloads validate and Pydantic fills defaults (capabilities/health = unknown — fail-closed under `--require-*`, Pitfall 5). This matches the additive `schema_version: 1` *output* contract philosophy and keeps `diff --old` working across the upgrade.
- If a bump to v5 is truly chosen: write the v4→v5 migration in `_validate_snapshot_payload` (fill defaults for missing new keys) *instead of* relying on the version check, update every hardcoded `4` (tests/factories/fixtures), and explicitly decide — separately — whether `AA_CACHE_SCHEMA_VERSION`/the `aa-benchmarks-v2-` prefix change (they should not: AA entry shapes didn't change; the workflow comment at `run-optimizer.yml:11-12` forbids `hashFiles` invalidation for exactly this reason).
- Do not store transient health *inside* per-model snapshot records if avoidable (see Pitfall 10): a v4 snapshot reloaded offline next week asserting last Tuesday's ttft as current health is provenance poison. If health is snapshotted, it belongs in snapshot metadata with `fetched_at`, and offline `select --snapshot` runs must label it with that timestamp (the same honesty rule as `aa_stale`).

**Warning signs:** Any PR changing `SNAPSHOT_SCHEMA_VERSION` without touching `optional=` or the hardcoded-4 tests; `diff` fixtures failing with "snapshot schema v4, expected v5"; CI runs fetching AA live despite a warm `aa-benchmarks-v2-` cache.

**Phase to address:** Capability (first phase to touch `NormalizedModel`); verified again in Health.

---

### Pitfall 7: Token-profile preset magic numbers shifting burn non-deterministically

**What goes wrong:**
`--token-profile` presets (`coding` mixes of input/cached/output tokens) change `requests_per_month` → `composite_burn_pct` → BPE and tier picks — but inconsistently: the published `select.json` (built via `fetch` then `select --snapshot`) uses one profile, a consumer re-running `select` locally uses another, and a preset tweak in code silently re-ranks tiers with no provenance in the output.

**Why it happens:**
Burn is *derived* from request estimates, and estimates are currently **baked at ingest**: `estimate_requests` (`catalogue.py:122-160`) computes per-request cost from the console-scraped profile (`profiles.by_model.get(model_id, profiles.default)` → `(profile_in*input + profile_cache*cache_read + profile_out*output)/1e6`), then `per_month = 5h × (_MONTH_FRACTION/_FIVE_HOUR_FRACTION)`, rounded to 3 significant digits (`_round_sig`). `compute_burn_pct` (`pareto.py:56-71`) is `1000/per_month × 100 × multiplier`. So a token profile is **not** orthogonal metadata like health — it legitimately moves burn. The traps:
- **Layer mismatch:** a `--token-profile` flag naturally lands on `select`/`rank`, but the snapshot already contains console-profile estimates. Recomputing at select time needs raw costs + allowances + the preset, and must override `request_estimates`/`monthly_allowance` consistently (plan application happens in `apply_plan`, `snapshot.py:74-80`). If the flag instead only affects the `fetch` path, offline `--snapshot` runs silently ignore it; if CI's `fetch` step doesn't pass it but `select` does (or vice versa), published output and local reproduction diverge.
- **Magic numbers:** preset tuples `(input, cached, output)` invented in code (e.g. "coding = 8000/2000/1000") have no provenance (unlike console profiles, which are scraped with a source URL, `console.py:31-38`). Unversioned presets mean yesterday's published `select.json` cannot be reproduced after a default tweak; `_round_sig` additionally hides small changes and creates step jumps at 3-digit boundaries, so two nearby presets can look identical or wildly different per model.
- **`requests_per_week` is half-built already:** `RequestEstimate.per_week` exists and is computed (`per_5h × 2.5`, `catalogue.py:157`), and `diff` already emits it (`engine/diff.py:24,101`) — but `select` explanations emit only `requests_per_5h`/`requests_per_month` (`formatters/select.py:187-188`) and `rank.json` only `requests_per_month` (`formatters/rank.py:88-89`). Emitting it in select/rank is additive and safe *if* it reuses `json_count`/`serialize_inf_float` (unlimited ⇒ `"unlimited"` string, `ingest/models.py:72-74`). Hand-rolling a numeric `inf` would emit invalid JSON (`Infinity`) and break every consumer — the exact failure the serializers exist to prevent.
- Non-determinism via defaults: a preset defaulting from "today's console profile" or from `SelectionCriteria.at` (price-basis time) makes the same `--snapshot` + flags produce different burn on different days.

**Consequences:** Tier churn attributed to "the model got worse" that is really a preset edit; consumers cannot audit why burn changed (`settings` doesn't record the profile); BPE regression tests flake around rounding boundaries.

**How to avoid:**
- Version and name presets as data (a `TOKEN_PROFILES` table beside `PROFILE_SPECS` in `pareto.py:25-29`), with the chosen preset's numbers recorded in `settings_payload` (`token_profile` + the resolved tuple) in every output that used it. Changing a preset's numbers is a deliberate, reviewable ranking change — call it out in the PR/commit, and expect `diff` tier churn.
- Pick **one layer**: either presets recompute estimates at selection time from snapshot costs/allowances (works offline, reproducible from published `snapshot.json`), or presets are a fetch-time input recorded in snapshot metadata (then `select --snapshot` must refuse/warn when the flag doesn't match the snapshot's recorded profile). Do not silently do both/neither. The select-time path is the only one consistent with `--price-basis`/`--at` precedent (`engine/pricing.py:apply_price_basis` runs at selection).
- Whatever the layer, `compute_burn_pct` must consume the *effective* estimate — add a test: same snapshot, two presets ⇒ burn/BPE change only via `per_month`, and `requests_per_week == per_5h × 2.5` shape invariant holds for every emitted model; unlimited models stay `"unlimited"` in all three fields.
- Keep the console-profile default byte-identical when no preset is given: default run on an existing fixture snapshot must produce identical `select.json` to pre-change code (golden test). Presets are opt-in; the published CI run's choice must be explicit in `run-optimizer.yml`.

**Warning signs:** `settings` in published `select.json` lacks the token profile actually used; golden-fixture output changes when the new flag is absent; preset numbers appear as bare literals in `catalogue.py`/`pareto.py` without a name/version comment; `requests_per_week` emitted as a float `Infinity` anywhere.

**Phase to address:** Token (preset table + layer decision + `settings` provenance before formatters emit `requests_per_week`).

---

### Pitfall 8: Published JSON Schemas freezing the wrong shape — or breaking the publish-only-on-success chain

**What goes wrong:**
Hand-written v1 schemas are published for `select.json`/`models.json`/`free-matrix.json` that don't match what the emitters actually produce (or freeze incidental shapes like `"Error"` sentinels and `additionalProperties: false`), then CI schema validation either (a) fails transiently and blocks publishing, or (b) passes in tests but rejects real consumer payloads — freezing a wrong contract that then can't be fixed additively.

**Why it happens:**
None of the three artifacts is emitted by a single Pydantic model (verified):
- `select.json` is hand-built dicts: `select_json_payload` + `format_select_all_json` (`formatters/select.py:33-118`) — top level is the primary plan payload **plus** `schema_version: 1` **plus** `plans{}`, each plan optionally nesting `profiles{}` (`--all-profiles`, which CI uses). `explanations`/`excluded` appear only with `--explain`; per-tier `privacy`, `price_multiplier`, `requests_per_*` appear only when present (`explain_tiers`, lines 186-195). Numbers like allowances/requests serialize `inf` as the string `"unlimited"`.
- `rank.json` is `model_dump(mode="json", exclude_none=True)` with empty-key popping (`formatters/rank.py:83-92`) — keys *disappear* when `None`, so a schema requiring `capabilities`/`privacy` presence fails intermittently depending on data.
- `models.json` is built by script code, not formatters: `build_models_rows` (`scripts/optimizer_issue/common.py:543-597`) emits `{model_id, name, status, tiers[], aa_ranking: bool|null, rank, reason}` merging three sources with fallbacks.
- `free-matrix.json` is built by **bash/jq in the workflow** (`run-optimizer.yml:306-322`): a top-level *array* of `{label, flags, model_id}` where `model_id` is the string `"Error"` on any sub-run failure and `"None"` when no free pick exists. A schema authored from intent ("model_id is a model id") rejects the emitter's real output; a schema authored from the emitter freezes `"Error"` as contract.
- Publish chain: `optimize` uploads the `docs-site` artifact only when `optimizer_status == 0` (lines 372-378), then fails the job if status ≠ 0 (380-386); `publish-pages.yml` deploys only on `workflow_run.conclusion == 'success'` (lines 42-44). A schema-validation step inserted *after* the upload step, or one that writes exit `4`/transient failures into `optimizer_status`, either deploys unvalidated output or blocks a good deploy for a transient validation-side failure. Conversely, validation living only in `live-tests` (which has `continue-on-error: true`, line 82) gives false confidence while a broken-shape site sails through `optimize`.

**Consequences:** Consumers validate against a schema that rejects legitimate additive payloads (or accept garbage); a schema bug becomes a publishing outage (last-good Pages deploy preserved — good — but stale forever, with the `aa-failure`-style signal missing because nobody wired one); or the frozen v1 schema must be broken to fix.

**How to avoid:**
- Derive/verify schemas against **real CI-produced artifacts**, not hand-mock shapes: contract tests (offline, fixture-driven) must validate the actual `format_select_all_json`/`format_rank_json`/`build_models_rows`/free-matrix outputs, including `--all-profiles` nesting, no-`--explain` absence, `"unlimited"` unions (`number | "unlimited"`), absent-vs-null keys (`exclude_none`), and the free-matrix `"Error"`/`"None"` sentinels — fix the emitter first if those sentinels shouldn't be contract (typed `null` instead of `"Error"` is an additive-safe improvement *before* freezing).
- Schema discipline for an additive contract: `required` only for truly stable keys (`schema_version`, `plans`/`tiers`…), `additionalProperties` **allowed** (default) so future additive fields don't break validators, enums only where the publisher controls the vocabulary. Publishing a schema is a promise; generate it from the emitter where possible (e.g. from Pydantic models for rank/models rows) or snapshot-test the committed schema against emitter output so drift fails in PR CI, not on Pages.
- Wire validation *inside* the `optimize` job **before** the artifact-upload step, folding failures into `optimizer_status` (real failure ⇒ exit 1 semantics, no upload, last-good deploy survives). Never let a *transient* validation-side failure (e.g. schema file fetch) masquerade as optimizer exit `4` or vice versa. Schemas must be copied into `out/site/` before upload (same block as `cp out/rank.json …`, lines 350-358) so they publish atomically with the data they describe — a schema deploy separated from its data deploy is a version-skew window.
- Version schemas by artifact (`select.v1.json` etc. or `$id` with version), published next to the data they describe; bumping is additive-only within v1 under PROJECT.md's compatibility constraint.

**Warning signs:** Schema `required` includes `explanations`/`privacy`/`requests_per_week`; `additionalProperties: false` anywhere; contract tests validating hand-written dict literals instead of formatter output; validation step placed after "Upload Docsify site artifact" in `run-optimizer.yml`; schemas present in repo but absent from a locally built `out/site/`.

**Phase to address:** Schema (emitter-first fixes, then freeze); ZDR (free-matrix emitter change must land *before* its schema freezes).

---

### Pitfall 9: Live-contract tests becoming flaky/blocking on transient AA exit 4 (and status-endpoint transients)

**What goes wrong:**
The schedule-only `live-tests` job — correctly non-blocking today (`continue-on-error: true`, `run-optimizer.yml:81-97`) — gets "hardened" into a gate that goes red on transient upstream failures (AA 429/5xx → exit `4`, status-endpoint 403/5xx, weekly top-6 rotation, models.dev/catalogue skew), training everyone to ignore red CI or block publishes on weather.

**Why it happens:**
Existing live tests already encode the right instincts, which new assertions can easily violate (`tests/live/test_contract.py`): `live_snapshot` fixture deletes `AA_API_KEY` (line 29-31) so `benchmark_source == "none"` and `test_select_yields_paid_tiers` *skips* rather than fails (85-91); `MAX_UNMATCHED = 2` tolerates small matching gaps (18-19). The failure modes for v0.2 additions:
- Asserting AA-derived outcomes live (paid tiers non-empty) without skipping on transient `BenchmarksUnavailableError` — note the existing handler skips on *any* `BenchmarksUnavailableError`; new code should distinguish `exc.transient` / `metadata.benchmark_error_transient` (the exit-4 classification, `cli.py:736-739`, `scripts/pareto_check.py`) and treat transient as skip/neutral, real as failure.
- Asserting exact status coverage ("breakdown has 6 specific ids", "every active model monitored") — rotation and the `payg`/`free` non-catalogue IDs (Pitfall 3) make this permanently flaky.
- Asserting every active model has capabilities from *both* sources — verified skew is 18/49 models.dev-only vs catalogue (Pitfall 5); with `MAX_UNMATCHED=2` accounting ("lacks X but is not in warnings"), a naive capability assertion fails every run.
- Making the job blocking by adding `needs: live-tests` downstream or removing `continue-on-error` — then a status-endpoint 403 (observed once in this environment with a bare urllib UA) or an AA outage blocks `optimize`'s publish path even though `optimize` itself handles AA staleness gracefully. Note `live-tests` currently runs in *parallel* with `test` (no `needs`), and `optimize` needs only `test` — preserve that topology.
- Secret dependence: live tests run on schedule/manual only; asserting anything requiring `AA_API_KEY`/1Password makes the suite unrunnable in fork/manual contexts (the `live_snapshot` fixture's key deletion is the precedent — live tests must need *no* secrets; the status endpoint is unauthenticated by design).

**Consequences:** Either red-noise CI that hides real contract breaks (the `continue-on-error` step still exits non-zero and prints `::warning::`, but nobody reads a permanently-red job), or publish blockages on transients — the exact outcome the exit-4 design exists to prevent on PRs (neutral Pareto check, `pr-ci.yml:221-239`).

**How to avoid:**
- Classify every live assertion: **structural** (JSON parses via the strict/tolerant parser; types; `schema_version` present; provenance `sources` has 200 + 64-char sha) ⇒ assert. **Coverage/values** (counts, specific model ids, operational status, tier picks) ⇒ warn-or-skip with the upstream value in the message. **Transient failures** (network, 429/5xx, AA exit 4 classification, status fetch failure) ⇒ `pytest.skip`, mirroring `test_select_yields_paid_tiers`.
- Keep `live-tests` non-blocking and parallel; never add it to `optimize.needs`. Its job is early warning in the Job Summary, not gating.
- Budget live runtime: session-scoped `live_snapshot` fixture (one fetch shared by all tests) is the pattern — new status/capability probes should ride the same snapshot/provenance rather than re-fetching per test (status payload alone is ~90 KB; models.dev ~7 MB).
- Assert the *degradation contract* live, offline-style: a live run with status endpoint unreachable (simulated by URL override/env in offline tests) must still produce tiers with `health.state == "unknown"` and exit 0 — that property is testable offline with fixtures and is the real invariant.

**Warning signs:** `live-tests` job red while `optimize` is green (or vice versa) more than once; live assertions naming specific model IDs; `continue-on-error` removed; tests requiring `AA_API_KEY`; live job duration climbing toward its 10-minute timeout (`run-optimizer.yml:71`).

**Phase to address:** Live CI (after Health/Capability emitters exist; classification discipline is the deliverable, not more assertions).

---

### Pitfall 10: Status fetch wired into the snapshot fetch path — blocking, raising, or polluting provenance/reproducibility

**What goes wrong:**
Status ingestion is added as another `ThreadPoolExecutor` future in `_fetch_and_build_snapshot` (or inside `create_snapshot` merging), so a status outage/403/slow response aborts or delays the whole snapshot; or its failure triggers the stale-OpenCode-cache fallback, discarding a perfectly good fresh catalogue; or health (5-minute medians) is baked into snapshots/`diff` so every 2-hour run churns.

**Why it happens:**
`_fetch_and_build` (`ingest/snapshot.py:474-497`) submits catalogue/docs/models.dev/console/AA futures and calls `.result()` on each — *any* raise aborts snapshot construction. Console profiles are the cautionary precedent: their failure deliberately raises `ValueError("refusing to build a snapshot without request estimates")` (lines 502-507) because estimates are load-bearing. Health is the opposite: load-bearing for nothing. If it is raised like console, `cli.py:_load_or_fetch_snapshot` catches `(httpx.HTTPError, OSError, ValueError)` (line 221) and falls back to a *stale cached OpenCode snapshot* — i.e. a status-endpoint hiccup silently downgrades catalogue freshness, AA provenance, and potentially exit behavior, while `fetch.log` (which is **published** to Pages, `run-optimizer.yml:357`) shows a misleading "live fetch failed". Related wiring traps in the same function: `_SourceRecorder` (lines 402-426) hooks the shared client and records only whitelisted URLs (`_SOURCE_LABELS`) — a status entry must be added deliberately (digest/size only, never body: the payload is 90 KB with 200 incidents + 7-day history) or provenance silently omits it; and the recorder already `response.read()`s bodies under a lock, so parallel status fetch is safe only via the same shared client/hooks path. Finally, if health lands on `NormalizedModel`, it flows automatically into `rank.json` (`model_dump`), snapshot.json, and `diff` capability comparisons (`engine/diff.py:CAPABILITY_FIELDS`, `has_changes()` → `diff --fail-on-change` exit 2 churn every run as ttft/tps flap).

**Consequences:** Status weather becomes optimizer weather: failed/delayed publishes, stale-catalogue fallbacks, `diff --fail-on-change` permanently dirty, and published snapshots whose "health" is a stale 5-minute median presented as current.

**How to avoid:**
- Status fetch is **best-effort by construction**: own module, `client_scope` client, swallow *all* failures into `(None, warning_str)` (the `fetch_models_dev` returning `{}` pattern), never raise into `_fetch_and_build`. Its futures `.result()` must be wrapped so exceptions degrade to "health unavailable" — and a dedicated offline test proves snapshot building succeeds with the status URL forced to 404/403/timeout.
- Never let status failure reach `cli.py:221`'s fallback or change exit codes: no new exception types escape `fetch_and_build_snapshot` for health; `BenchmarksUnavailableError` classification (exit 4) remains AA-only.
- Keep health **out** of `NormalizedModel` snapshot persistence if possible: attach at fetch→select time as run-scoped metadata (like `benchmark_stats`), with `fetched_at`; if it must be snapshotted, exclude it from `diff` fields and label its timestamp everywhere it's shown. At minimum, do not add health fields to `diff.CAPABILITY_FIELDS`/`PRICING_FIELDS`.
- Register the status URL in `_SOURCE_LABELS` so provenance (`sources.status`: url/status/fetched_at/sha256/bytes) is recorded like every other source — digests only.

**Warning signs:** `fetch` failing or falling back to stale cache while catalogue/docs are healthy; `diff --fail-on-change` dirty on health-only changes; `snapshot.json` growing by tens of KB of incidents/history; status warnings appearing in the published `fetch-log.txt` framed as fetch failures (warnings are fine; misleading framing is the tell).

**Phase to address:** Health (fetch wiring + degradation contract before any filter work).

---

### Pitfall 11: Leaking credentials into the public status request, logs, or published artifacts

**What goes wrong:**
The AA key (or 1Password service token) env present in `run-optimizer` leaks to `status.opencode.ai` (wrong host, wrong auth), or into `fetch.log`/`full-output.txt` which are copied onto public GitHub Pages (`run-optimizer.yml:356-357`), or into the snapshot's recorded `sources`/error strings.

**Why it happens:**
The workflow loads `AA_API_KEY` into the job env via 1Password (`run-optimizer.yml:140-146`, `export-env: true`), and snapshot fetching shares **one** `httpx.Client` across ThreadPool threads (`snapshot.py:442-446` hook installation is explicitly thread-aware). The AA module is careful: key goes in a per-request `x-api-key` header (`artificial_analysis.py:420-424`) and error formatting strips the key from echoed bodies (`_format_http_error`, lines 330-358). New code has three leak paths: (a) setting auth/cookie headers on the *shared* client "for convenience" so the status request inherits them; (b) putting a secret in a query param (AA precedent uses headers — keep it that way; URLs get logged by `_SourceRecorder` and by httpx error strings surfaced via `cli.py:728-730 report_error`); (c) logging request/response detail from the status fetch into warnings that land in published `fetch-log.txt`/`full-output.txt`/`snapshot.json` (warnings list is serialized into the snapshot, `snapshot.py:501-574`). The status endpoint needs **no credentials at all** — any header beyond `User-Agent`/`Accept` is suspect.

**Consequences:** Credential disclosure to a third-party endpoint and/or permanent publication on Pages; a leaked AA key also burns quota via the cooldown-file accounting (`aa-ratelimit.json`).

**How to avoid:**
- Status client: fresh `client_scope` (or the shared client read-only), headers = `User-Agent` only (set by `client_scope`, `http.py:34`). Add a test with a mock transport asserting no `Authorization`/`x-api-key`/cookie header is sent to the status host, and that the AA host still receives its key per-request (not via client headers).
- Error/warning text for status failures: type + status code only, following `_format_http_error`'s key-stripping precedent; never echo request headers, env values, or response bodies into warnings (bodies can be 90 KB of HTML on the wrong-host 404 — Pitfall 2 — which would also bloat published logs).
- Record provenance via `_SourceRecorder` (url/status/sha/bytes) — never store the status body or headers in snapshot metadata.

**Warning signs:** `Authorization`/`x-api-key` appearing in a new ingest module; `client.headers.update(...)` anywhere; secrets interpolated into URLs; `fetch-log.txt` on the published site containing anything beyond timestamps, URLs, status codes, and digests.

**Phase to address:** Health (client construction); Schema/Live CI (artifact-content assertion: published `out/site` contains no env-secret patterns — a cheap grep test in CI).

---
## Technical Debt Patterns

Shortcuts that seem reasonable but create long-term problems.

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|----------|-------------------|----------------|-----------------|
| Fuzzy-match status IDs with `norm_name`/suffix-stripping (copying AA matching) | Higher apparent health coverage day one | Confident wrong mappings (`*-free` conflation, `jev-1.13`→`jev-1.14`); unmonitored models penalized; debugging requires upstream archaeology | Never — exact `id` match against the `go` breakdown, else `unknown` (Pitfall 3) |
| Defaulting absent capability fields to `False` (`bool` with default) instead of `None` | Simpler types; schemas with required booleans | Absence becomes "unsupported" — 14/37 catalogue `structured_output` absences published as false; `--require-*` semantics corrupted | Never — tri-state `bool \| None` is the contract (Pitfall 5) |
| Letting models.dev backfill overwrite catalogue `False` (copying the `if not m.x` merge idiom) | Fewer `None`s in output | Fail-open gates: models.dev says `tool_call: true` for 49/49 while catalogue says `supported: false` for 6 | Never — catalogue authoritative, fill only `None` (the `_merge_privacy` rule) |
| Adding health/capability fields to `NormalizedModel` and bumping snapshot to v5 reflexively | "Clean" version hygiene | `diff --old` broken across upgrade; caches dropped; hardcoded-4 test churn; published v4 `snapshot.json` unparseable | Only with a v4→v5 migration in `_validate_snapshot_payload` and separate justification — default is stay-on-v4 + `optional` set (Pitfall 6) |
| Hand-writing JSON Schemas from intended shapes, validating only fixtures | Fast schema phase | Schema rejects real emitter output (`"unlimited"` strings, `exclude_none` absences, `--all-profiles` nesting, `"Error"` sentinels) or freezes them | Never — validate actual formatter/workflow output offline (Pitfall 8) |
| Embedding token presets as bare tuples in `catalogue.py` | No new config surface | Unversioned magic numbers re-rank tiers invisibly; published output unreproducible; `_round_sig` step-jumps blamed on models | Never — named, versioned table + `settings` provenance (Pitfall 7) |
| Storing the whole status payload (incidents/history) in snapshot metadata "for audit" | Complete provenance | +90 KB per snapshot, 200-entry incident churn in `diff`, stale incidents mistaken for current state | Never — store extracted current state + digest via `_SourceRecorder` |
| Making `live-tests` blocking to "take CI seriously" | Red builds get attention | Publish path blocked on AA/status transients; exactly what exit-4 neutrality was built to avoid | Never — structural asserts + skip-on-transient, job stays non-blocking (Pitfall 9) |

## Integration Gotchas

Common mistakes when connecting to external services.

| Integration | Common Mistake | Correct Approach |
|-------------|----------------|------------------|
| OpenCode status API | Using `https://opencode.ai/api/status` from the brief (verified 404 HTML, 2026-12-14) | `https://status.opencode.ai/api/status`; treat non-JSON as unavailable (Pitfall 2) |
| OpenCode status API | Reading current state from `incidents[]` (200-entry history with resolved events and `*-free` model ids) | Current state from `components[].breakdown[]`; incidents are history only (Pitfall 3) |
| OpenCode status API | Merging `payg`/`free` breakdowns into Go model health (overlapping ids, different states; most `free` ids aren't catalogue ids) | Only the `go` component maps to Go catalogue models, by exact id (Pitfall 3) |
| OpenCode status API | Bare `Literal` enums / non-strict bools on the wire boundary; required `speed.ttft` | Tolerant coercion layer → unknown/`None`; `type(v) is bool`; empty `speed:{}` ⇒ `None`s (Pitfall 4) |
| OpenCode status API | Raising from the status future inside `_fetch_and_build_snapshot`, triggering stale-catalogue fallback in `cli.py` | Best-effort module returning `None` + warning; snapshot build provably succeeds with status down (Pitfall 10) |
| Models.dev capabilities | Reading `tools`/`tool_calling`/`thinking` keys (don't exist); expecting `structured_output` always present (absent 20/49) | Alias table: `tool_call`, `reasoning`, `structured_output?`, vision from `modalities.input ∋ image*` (Pitfall 5) |
| Go catalogue capabilities | Reading flat booleans `capabilities.tools` (actually `{supported: bool}` dict); exact `"image"` modality match (actually `image/jpeg` etc.) | Nested-`supported` extraction; `startswith("image")` vision derivation (Pitfall 5) |
| Console token profiles → presets | Applying `--token-profile` only on the fetch path (estimates are baked at ingest, `catalogue.py:140`) while `select --snapshot` ignores it | Decide one layer (select-time recompute preferred); record preset in `settings` (Pitfall 7) |
| `free-matrix.json` (workflow jq) | Emitting per-model ZDR via jq `//` defaults — jq `//` treats `false` as absent, and `.privacy` is null when privacy is `None`; copying CI's `--allow-free-training` into the "Default" row (rows are built per-flag-combo at `run-optimizer.yml:306-322`) | Emit explicit `zdr: true\|false\|null` from the model's privacy record (null when unknown — never coerce to `true`); recipes use `select(.zdr == true)`; test recipes with `jq` against a real artifact in CI |
| GitHub Pages publish | Validating schemas after artifact upload, or folding transient validation failures into exit `4` | Validate inside `optimize` before upload; failures ⇒ no upload, last-good deploy preserved (Pitfall 8) |
| AA cache (CI) | Bumping `aa-benchmarks-v2-` prefix when snapshot schema changes (three workflow files + string-asserting tests) | AA keys version only AA entry shapes (`AA_CACHE_SCHEMA_VERSION`); snapshot bumps don't touch them (Pitfall 6) |

## Performance Traps

Patterns that work at small scale but fail as usage grows.

| Trap | Symptoms | Prevention | When It Breaks |
|------|----------|------------|----------------|
| Re-fetching models.dev (7 MB) / status (90 KB) per test or per flag combo | Live job approaches 10-min timeout; upstream rate discomfort | Session-scoped fixtures (existing `live_snapshot` pattern); one fetch per run, ThreadPool in `_fetch_and_build` already parallelizes | Immediately in Live CI phase if probes are added per-test |
| `_SourceRecorder` reading full bodies for a new whitelisted URL | Lock-held body hashing on shared client threads | Whitelist status URL for digest-only recording (it already stores sha/bytes only) — but never store the body; keep incidents/history out of snapshots | ~90 KB × every 2-hour run published if body persisted |
| Free-matrix loop spawning 4 full `select` runs (already the case) + ZDR enrichment per row | Workflow wall-time creep; each sub-run re-derives picks | Enrich ZDR from the snapshot/pick data already fetched, not extra CLI runs; keep the loop's `"Error"` handling explicit | When ZDR phase tempts a per-row snapshot reload |
| History/incidents retention | Snapshot.json bloat, `diff` noise | Extract current component state only; discard history server-side of the parser | First publish after storing raw payload |

## Security Mistakes

Domain-specific security issues beyond general web security.

| Mistake | Risk | Prevention |
|---------|------|------------|
| Sending `AA_API_KEY` (present in job env, loaded from 1Password) or any auth header to the public status endpoint | Credential disclosure to third party; key visible in any echoed error/log | Status requests carry only `User-Agent` via `client_scope`; mock-transport test asserts header absence (Pitfall 11) |
| Auth on the shared snapshot `httpx.Client` (headers set client-wide for AA convenience) | Every ThreadPool fetch (catalogue, docs, console JS, models.dev, status) inherits credentials | Per-request header for AA only, per `artificial_analysis.py:422` precedent; never `client.headers.update` with secrets |
| Echoing upstream bodies/headers into warnings | Warnings are serialized into `snapshot.json` and published `fetch-log.txt` | Type+status-code only; strip secrets per `_format_http_error` precedent (Pitfall 11) |
| Treating untrusted status/catalogue JSON as trusted types (truthiness, bare `Literal`) | Type-confusion: `"false"`→True, unknown enum→default operational, bool-as-int in numbers | Tolerant coercion + `StrictBool`/`type is bool` guards (Pitfall 4) |
| Putting secrets in URLs/query params for any new upstream | URLs are recorded by `_SourceRecorder` and surfaced in error messages (`cli.py:report_error`) | Headers only, AA-style; URLs in provenance stay secret-free |

## UX Pitfalls

Common user experience mistakes in this domain.

| Pitfall | User Impact | Better Approach |
|---------|-------------|-----------------|
| Publishing `health.state: "unknown"` without explanation | Consumers read unknown as broken/down; support burden | Emit `monitored: false` + reason string; docs state the six-per-plan coverage rule and weekly rotation |
| `--require-*` excluding models with no named reason in `excluded`/`models.json` | Picks look arbitrary; `--prefer` warns "not found" for a capability-excluded model | Route reasons through `exclusion_reasons`; extend `_preferred_issues` beyond privacy |
| `jq` recipes using `//` fallbacks or truthiness on `zdr` | Recipes silently include/exclude wrong models (`false // x` ⇒ x in jq; `null` privacy) | Recipes with `== true` comparisons; CI-test every published recipe against a fixture artifact |
| Schema published but emitters drift (or vice versa) | Consumer validators reject good payloads / accept broken ones with no signal | Offline contract tests on real formatter output; schemas copied into `out/site` atomically with data (Pitfall 8) |
| Token preset invisible in output | Two consumers run "the same" command, get different tiers, trust collapses | Record `token_profile` (name + numbers) in `settings` of select/rank; document burn impact |
| Health flips causing tier churn every 2 hours when `--exclude-*` is on in CI | Published picks oscillate; `diff` noise hides real changes | Exclusion is opt-in CLI only; published CI run keeps default (no health exclusion) unless explicitly decided and documented |

## "Looks Done But Isn't" Checklist

Things that appear complete but are missing critical pieces.

- [ ] **Status ingestion:** Endpoint constant is `status.opencode.ai` (not `opencode.ai`) — verify with one live fetch returning JSON, not a fixture.
- [ ] **Health mapping:** Coverage test shows monitored ⊆ `go` breakdown ∩ catalogue by exact id; every other model is `unknown`, never `outage` — verify against the live payload shape.
- [ ] **BPE orthogonality:** Shuffled/removed health payload ⇒ byte-identical BPE/tiers on a fixture snapshot; `speed_tps` untouched by status `speed.tps`.
- [ ] **Graceful degradation:** Snapshot builds and `select` exits 0 with status URL forced to 404/403/timeout; no stale-catalogue fallback triggered by health failure.
- [ ] **Capabilities:** Alias-table unit tests per source (catalogue nested `supported`, models.dev `tool_call`, MIME vs short modality tokens); absent `structured_output` ⇒ `None`.
- [ ] **Fail-closed gates:** `--require-vision/tools/reasoning` exclude `None` *and* `False`, named in `excluded` reasons and `models.json`; `--prefer` on an excluded model warns with the capability reason.
- [ ] **Snapshot compat:** v4 fixture snapshot still loads and `diff --old` works across the change (or an explicit v4→v5 migration exists and hardcoded-4 tests updated); AA cache keys unchanged.
- [ ] **Token presets:** Default (no preset) golden output identical to pre-change; chosen preset + numbers recorded in `settings`; `requests_per_week` uses `json_count` (`"unlimited"` string) everywhere.
- [ ] **Schemas:** Contract tests validate real formatter/script/workflow output incl. `--all-profiles`, no-`--explain`, `exclude_none`, `"unlimited"`; no `additionalProperties: false`; schemas land in `out/site` before artifact upload.
- [ ] **Publish chain:** Schema failure ⇒ no artifact upload (job fails before upload step); transient failures never mapped to exit `4`; last-good Pages deploy untouched.
- [ ] **Live CI:** Assertions classified structural vs coverage; transient ⇒ skip; job still parallel + `continue-on-error`; no secrets required.
- [ ] **Secrets:** Mock-transport test proves no auth header to status host; published artifacts grep-clean for secret patterns; status body never persisted (digest only).

## Recovery Strategies

When pitfalls occur despite prevention, how to recover.

| Pitfall | Recovery Cost | Recovery Steps |
|---------|---------------|----------------|
| BPE contamination discovered post-publish | MEDIUM | Revert the health→scoring wiring (filter-in-criteria only); republish via next scheduled run (publish-only-on-success means the bad deploy is live until then — announce via `aa-failure`-style issue if picks moved materially); golden orthogonality test prevents recurrence |
| Wrong status URL / mapping errors | LOW | Fix constant/matcher; health is metadata, no republishing emergency unless `--exclude-*` was used in CI (it isn't by default) — next scheduled run corrects `select.json`/`models.json` |
| Snapshot v4→v5 breakage | MEDIUM | Add migration in `_validate_snapshot_payload` (fill new fields with defaults for v4 payloads) or revert version bump + add fields to `optional`; users' saved v4 snapshots work again without re-fetch |
| Schema freezes wrong shape | HIGH | Additive-only fix within v1 if possible (loosen `required`, allow additional); if a wrong-typed field was frozen, publish v2 schema alongside and keep v1 accepting superset — consumers pinned to v1 breakage is a breaking-change negotiation, hence emitter-first discipline |
| Live tests blocking/flaky | LOW | Restore `continue-on-error` + parallel topology; reclassify assertions to skip-on-transient; no data recovery needed |
| Secret leaked to status endpoint or Pages artifact | HIGH | Rotate the credential immediately (AA key via 1Password; treat published `fetch-log.txt` as public forever — rotation, not deletion, is the fix); audit `_SourceRecorder`/warnings paths for the leak route |

## Pitfall-to-Phase Mapping

How roadmap phases should address these pitfalls.

| Pitfall | Prevention Phase | Verification |
|---------|------------------|--------------|
| 1. Silent BPE contamination | Health (constraint + test); Capability (same test) | Shuffled-health golden test; no health reads in `pareto.py`/`tiers.py` ranking |
| 2. Wrong status URL | Health | Live probe returns JSON from `status.opencode.ai`; structural live test |
| 3. Status ID mapping / six-model coverage | Health | Coverage invariant test; `unknown` for unmatched; exact-id `go`-only matcher |
| 4. Upstream schema drift (status/capabilities) | Health; Capability | Tolerant-parser tests with mutated payloads (new enum, `{}` speed, string bools) |
| 5. Capability key mismatches / fail-open | Capability | Per-source alias fixtures; `--require-*` excludes `None` and `False` with named reasons |
| 6. Snapshot v4→v5 breakage | Capability; re-verified in Health | v4 fixture loads; `diff --old` across boundary; AA keys untouched |
| 7. Token-preset magic numbers | Token | Golden default output unchanged; preset recorded in `settings`; week/5h/month invariants |
| 8. Schema freeze / publish chain | Schema; ZDR (free-matrix emitter first) | Offline contract tests on real emitters; validation before upload step; schemas in `out/site` |
| 9. Live tests flaky/blocking | Live CI | Transient-skip tests; job topology unchanged (`continue-on-error`, parallel) |
| 10. Status fetch in snapshot path | Health | Forced-404/403 snapshot-build test; exit codes unchanged; digest-only provenance |
| 11. Secret leakage | Health | Mock-transport header test; artifact grep test |
| Free-matrix ZDR semantics (jq `//`, null privacy, per-row flags) | ZDR | Recipe tests with `jq` on fixture; `zdr` tri-state emitted (`true/false/null`) |

**Phases needing deeper research before/at planning:** **Health** — endpoint behavior is verified live today, but enum vocabulary, rotation cadence, and `stale` semantics are upstream-controlled; plan a small spike to lock the tolerant-parser mapping table. **Capability** — precedence (catalogue vs models.dev) and the `structured_output`-absence semantics need an explicit decision recorded before coding. **Schema** — emitter-first audit (sentinels, `exclude_none`, conditional keys) is itself a research task; do not freeze before it. Token and ZDR phases are standard-pattern work given the layer decisions in Pitfalls 7 and the ZDR row above.

## Sources

- Repo inspection (2026-12-14): `src/opencode_go_model_optimizer/engine/pareto.py`, `tiers.py`, `criteria.py`; `ingest/models.py`, `snapshot.py`, `catalogue.py`, `models_dev.py`, `console.py`, `http.py`, `cache.py`, `artificial_analysis.py`; `formatters/select.py`, `rank.py`; `cli.py`, `cli_parser.py`; `scripts/render_optimizer_issue.py`, `scripts/optimizer_issue/common.py`, `scripts/pareto_check.py`; `.github/workflows/run-optimizer.yml`, `publish-pages.yml`, `ci.yml`, `pr-ci.yml`; `tests/live/test_contract.py`, `tests/live/conftest.py` — HIGH confidence (primary source).
- Live fetch `GET https://status.opencode.ai/api/status` (200 JSON, ~90 KB) and `GET https://opencode.ai/api/status` (404 HTML) on 2026-12-14; status page FAQ at status.opencode.ai ("six most-used models over the past week", "GET /api/status … No authentication is required") — HIGH confidence (directly verified, primary source).
- Live fetch `GET https://opencode.ai/inference/go/v1/models` (37 models; nested `capabilities.{tools,reasoning}.supported`, MIME modalities, `structured_output` absent 14/37) and `GET https://models.dev/api.json` `opencode-go` provider (49 models; `tool_call`/`reasoning` all-true, `structured_output` absent 20/49) on 2026-12-14 — HIGH confidence (directly verified counts).
- Pydantic v2.12.5 docs via Context7 (`/pydantic/pydantic`): default `extra="ignore"`, `extra="forbid"` raising `extra_forbidden`, `StrictBool`/strict mode bool-only, `Literal`/Enum unknown values raising `ValidationError` — MEDIUM confidence (Context7 verified seam; docs, not live behavior).
- Third-party OpenCode status plugin documentation (endpoint origin-cached ~15 s, reason vocabulary incl. `availability`, unknown→`unknown` degradation guidance) via web search — MEDIUM/LOW confidence; treat reason vocabulary as open-ended regardless (Pitfall 4 design does not depend on the exact list).

---
*Pitfalls research for: OpenCode Go Model Optimizer v0.2 Control Plane & Ecosystem Signals*
*Researched: 2026-12-14*


