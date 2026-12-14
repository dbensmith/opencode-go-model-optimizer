"""Snapshot generator and persistence for OpenCode Go models."""

import concurrent.futures
import hashlib
import json
import math
import os
import sys
import threading
import time
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from opencode_go_model_optimizer.constants import PROG as _PROG
from opencode_go_model_optimizer.ingest.artificial_analysis import (
    CachedBenchmarks,
    fetch_aa_benchmarks,
    load_cached_aa_benchmarks_with_age,
    lookup_aa_benchmark,
    save_cached_aa_benchmarks,
)
from opencode_go_model_optimizer.ingest.cache import (
    cache_path,
    read_json_object,
    write_cache_text,
)
from opencode_go_model_optimizer.ingest.catalogue import (
    DEFAULT_MODELS_HTTP_URL,
    apply_request_estimates,
    fetch_catalogue,
)
from opencode_go_model_optimizer.ingest.console import CONSOLE_PAGE_URL, fetch_console_profiles
from opencode_go_model_optimizer.ingest.docs import (
    DOCS_URL,
    fetch_docs_mdx,
    norm_name,
    parse_privacy,
)
from opencode_go_model_optimizer.ingest.http import atomic_write_text, client_scope
from opencode_go_model_optimizer.ingest.models import (
    DEFAULT_PLAN,
    PLANS,
    SNAPSHOT_SCHEMA_VERSION,
    NormalizedModel,
    Privacy,
    Snapshot,
    SnapshotMetadata,
    classify_catalog_model,
    is_model_available,
    plan_allowance_for,
)
from opencode_go_model_optimizer.ingest.models_dev import MODELS_DEV_URL, fetch_models_dev
from opencode_go_model_optimizer.timestamps import format_age, format_timestamp

__all__ = [
    "apply_plan",
    "create_snapshot",
    "fetch_and_build_snapshot",
    "get_cache_snapshot_path",
    "load_cached_snapshot",
    "load_snapshot",
    "merge_catalogue_metadata",
    "merge_privacy",
    "plan_models",
    "save_cached_snapshot",
    "save_snapshot",
]


def apply_plan(models: list[NormalizedModel], plan: str) -> list[NormalizedModel]:
    """Apply plan-specific monthly allowances and request estimates to models."""
    for m in models:
        if m.plan_allowances:
            m.monthly_allowance = plan_allowance_for(m, plan)
        m.request_estimate = m.request_estimates.get(plan)
    return models


def plan_models(models: Sequence[NormalizedModel], plan: str) -> list[NormalizedModel]:
    """Return deep-copied models with the requested plan applied."""
    return apply_plan([m.model_copy(deep=True) for m in models], plan)


def _lookup_named_row(
    m: NormalizedModel, by_norm: dict[str, dict[str, Any]]
) -> tuple[str, dict[str, Any]] | None:
    """Find a docs row by display name or model ID (normalized first)."""
    for key in (norm_name(m.name), norm_name(m.id)):
        row = by_norm.get(key)
        if row:
            return key, row
    return None


def merge_catalogue_metadata(
    models: list[NormalizedModel],
    aa_benchmarks: dict[str, dict[str, Any]] | None = None,
    models_dev_metadata: dict[str, dict[str, Any]] | None = None,
) -> list[NormalizedModel]:
    """Attach AA benchmarks and backfill missing metadata from models.dev."""
    benchmarks = aa_benchmarks or {}
    external_metadata = models_dev_metadata or {}
    for m in models:
        key_name = norm_name(m.name)
        key_id = norm_name(m.id)
        metadata = (
            external_metadata.get(m.id)
            or external_metadata.get(key_id)
            or external_metadata.get(key_name)
        )
        if metadata:
            if not m.release_date and metadata.get("release_date"):
                m.release_date = str(metadata["release_date"])
            if m.limit.context == 0 and metadata.get("context"):
                m.limit.context = int(metadata["context"])
            if m.limit.output == 0 and metadata.get("output"):
                m.limit.output = int(metadata["output"])

        bench = lookup_aa_benchmark(m, benchmarks)
        if bench:
            if m.aa_iq is None:
                m.aa_iq = bench.get("iq")
            if m.aa_engineering is None:
                m.aa_engineering = bench.get("engineering")
            if m.speed_tps is None:
                m.speed_tps = bench.get("tps")
            if not m.aa_categories:
                categories = bench.get("categories")
                if isinstance(categories, dict):
                    m.aa_categories = {
                        str(k): float(v)
                        for k, v in categories.items()
                        if isinstance(v, (int, float)) and not isinstance(v, bool)
                    }
    return models


def _merge_privacy(existing: Privacy | None, docs_row: dict[str, Any]) -> Privacy:
    """Combine catalogue Go flags with docs retention/notes, keeping catalogue flags.

    The Go models API is authoritative for training/ZDR/region flags; the docs privacy
    table contributes retention days, notes and agreement dates that the API does not
    publish.
    """
    docs = Privacy(**docs_row)
    if existing is None:
        return docs
    data = existing.model_dump()
    for field in ("trains_on_data", "retention_days", "zdr"):
        if getattr(existing, field) is None:
            value = getattr(docs, field)
            if value is not None:
                data[field] = value
    if docs.requires_global_region:
        data["requires_global_region"] = True
    if docs.note:
        data["note"] = f"{existing.note} {docs.note}" if existing.note else docs.note
    if docs.agreement_valid_until:
        data["agreement_valid_until"] = docs.agreement_valid_until
    return Privacy(**data)


def merge_privacy(
    models: list[NormalizedModel],
    privacy: dict[str, dict[str, Any]],
    warnings: list[str] | None = None,
    now: datetime | None = None,
) -> None:
    """Attach docs privacy rows to models by name or model ID.

    Catalogue-provided Go flags are preserved; docs retention and notes are merged in.
    `warnings`, if given, receives messages about active models without a privacy row and
    expired ZDR agreement dates (relative to `now`).
    """
    by_norm = {norm_name(n): row for n, row in privacy.items() if norm_name(n)}
    missing: list[str] = []
    expired: set[str] = set()
    today = (now or datetime.now(UTC)).date().isoformat()
    for m in models:
        found = _lookup_named_row(m, by_norm)
        if not found:
            if is_model_available(m) and m.model_type == "chat" and m.privacy is None:
                missing.append(m.id)
            continue
        m.privacy = _merge_privacy(m.privacy, found[1])
        until = m.privacy.agreement_valid_until
        if until and until < today:
            expired.add(until)
    if warnings is None:
        return
    if missing:
        warnings.append(
            f"{len(missing)} available model(s) have no docs privacy row: "
            + ", ".join(missing)
            + " (and no Go privacy flags)"
        )
    for until in sorted(expired):
        warnings.append(f"privacy agreement date {until} is in the past; docs may be stale")


def _collect_model_warnings(models: list[NormalizedModel], plan: str) -> list[str]:
    """Collect catalogue allowance, anomaly, and multiplier warnings for ``models``."""
    from opencode_go_model_optimizer.engine.pricing import validate_multiplier

    warnings: list[str] = []
    if not any(m.plan_allowances for m in models):
        warnings.append("no per-plan usage from the Go models API; no allowance was applied")
    else:
        classified = [(m.id, *classify_catalog_model(m, plan)) for m in models]
        no_usage = sorted(
            model_id
            for model_id, kind, reason in classified
            if kind == "dropped" and reason.startswith("no published allowance")
        )
        if no_usage:
            warnings.append(
                f"{len(no_usage)} active paid model(s) have no published allowance for plan "
                f"{plan}: " + ", ".join(no_usage)
            )
        anomalies = sorted(
            model_id
            for model_id, kind, reason in classified
            if kind == "dropped" and reason.startswith("catalogue inconsistency")
        )
        if anomalies:
            warnings.append(
                f"catalogue inconsistency: {len(anomalies)} zero-priced model(s) publish an "
                "allowance: " + ", ".join(anomalies)
            )

    for m in models:
        for mult in m.multipliers:
            reason = validate_multiplier(mult)
            if reason:
                warnings.append(
                    f"ignoring unsupported price multiplier on {m.id} ({reason}); "
                    "prices for it may be understated"
                )
    return warnings


def create_snapshot(
    models: list[NormalizedModel],
    plan: str = DEFAULT_PLAN,
    aa_benchmarks: dict[str, dict[str, Any]] | None = None,
    source_catalogue: str = "live",
    source_docs: str = "live",
    models_dev_metadata: dict[str, dict[str, Any]] | None = None,
    benchmark_source: str = "none",
    benchmark_error: str | None = None,
    benchmark_error_transient: bool = False,
    benchmark_stats: dict[str, Any] | None = None,
    intelligence_fetched_at: str | None = None,
    warnings: list[str] | None = None,
    privacy: dict[str, dict[str, Any]] | None = None,
    sources: dict[str, dict[str, Any]] | None = None,
) -> Snapshot:
    """Create an immutable normalized Snapshot instance."""
    all_warnings = [*list(warnings or []), *_collect_model_warnings(models, plan)]
    merged_models = merge_catalogue_metadata(
        models,
        aa_benchmarks=aa_benchmarks,
        models_dev_metadata=models_dev_metadata,
    )
    now = datetime.now(UTC)
    if privacy is not None:
        if not privacy:
            all_warnings.append(
                "docs Privacy table is missing or empty; privacy/region filters may be incomplete"
            )
        merge_privacy(merged_models, privacy, all_warnings, now)

    apply_plan(merged_models, plan)

    return Snapshot(
        schema_version=SNAPSHOT_SCHEMA_VERSION,
        opencode_fetched_at=format_timestamp(now),
        intelligence_fetched_at=intelligence_fetched_at,
        plan=plan,
        models=merged_models,
        metadata=SnapshotMetadata(
            source_catalogue=source_catalogue,
            source_docs=source_docs,
            catalogue_count=len(models),
            benchmark_source=benchmark_source,
            benchmark_error=benchmark_error,
            benchmark_error_transient=benchmark_error_transient,
            benchmark_stats=benchmark_stats,
            sources=dict(sources or {}),
        ),
        warnings=all_warnings,
    )


def save_snapshot(snapshot: Snapshot, path: str | Path) -> None:
    """Write snapshot to a JSON file."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(p, snapshot.model_dump_json(indent=2))


_SNAPSHOT_KEYS = ("schema_version", "opencode_fetched_at", "plan", "models", "metadata", "warnings")


def _validate_snapshot_payload(payload: Any) -> Snapshot:
    """Validate a payload against the current snapshot schema only."""
    if not isinstance(payload, dict):
        raise ValueError("snapshot must be a JSON object")
    version = payload.get("schema_version")
    if version != SNAPSHOT_SCHEMA_VERSION:
        raise ValueError(
            f"snapshot schema v{version}, expected v{SNAPSHOT_SCHEMA_VERSION}; re-run fetch"
        )
    missing = [key for key in _SNAPSHOT_KEYS if key not in payload]
    if missing:
        raise ValueError(f"snapshot missing {', '.join(missing)}; re-run fetch")
    models = payload["models"]
    if not isinstance(models, list):
        raise ValueError("snapshot models must be a list; re-run fetch")
    # Privacy and multipliers can be absent from live data; every other model field is
    # part of the current schema and must be present in a published snapshot.
    optional = frozenset({"privacy", "multipliers"})
    model_fields = tuple(NormalizedModel.model_fields)
    for index, model in enumerate(models):
        if not isinstance(model, dict):
            raise ValueError(f"snapshot model {index} must be an object; re-run fetch")
        missing_model_keys = [
            key for key in model_fields if key not in model and key not in optional
        ]
        if missing_model_keys:
            raise ValueError(
                f"snapshot model {index} missing {', '.join(missing_model_keys)}; re-run fetch"
            )
    return Snapshot.model_validate(payload)


def load_snapshot(path: str | Path) -> Snapshot:
    """Load a snapshot, rejecting any file that is not the current schema."""
    p = Path(path)
    return _validate_snapshot_payload(json.loads(p.read_text(encoding="utf-8")))


def get_cache_snapshot_path(plan: str = DEFAULT_PLAN) -> Path:
    """Return filesystem path for the local cached snapshot."""
    return cache_path(f"snapshot-{plan}.json")


def load_cached_snapshot(plan: str = DEFAULT_PLAN, ttl_seconds: float = 3600) -> Snapshot | None:
    """Load cached snapshot if within TTL, else return None.

    Pass ``math.inf`` as the TTL to accept a cache file of any age.
    """
    if ttl_seconds <= 0:
        return None

    now = time.time()
    candidates = [plan, *(p for p in PLANS if p != plan)]
    for candidate in candidates:
        path = get_cache_snapshot_path(plan=candidate)
        try:
            if now - path.stat().st_mtime > ttl_seconds:
                continue
        except OSError:
            continue
        payload = read_json_object(path)
        if payload is None:
            continue
        try:
            snap = _validate_snapshot_payload(payload)
        except ValueError:
            continue
        if candidate == plan:
            apply_plan(snap.models, plan)
            return snap
        if any(plan_allowance_for(m, plan) is not None for m in snap.models):
            apply_plan(snap.models, plan)
            snap.plan = plan
            return snap

    return None


def save_cached_snapshot(snapshot: Snapshot) -> Path | None:
    """Write snapshot to local cache directory and return the path."""
    return write_cache_text(
        get_cache_snapshot_path(plan=snapshot.plan), snapshot.model_dump_json(indent=2)
    )


_SOURCE_LABELS: dict[str, str] = {
    DEFAULT_MODELS_HTTP_URL: "catalogue",
    DOCS_URL: "docs",
    MODELS_DEV_URL: "models_dev",
    CONSOLE_PAGE_URL: "console",
}


class _SourceRecorder:
    """httpx response hook recording URL, status, time, sha256 and size per source.

    Only the OpenCode/models.dev sources are recorded (never Artificial Analysis), and
    only digests and sizes are kept, never bodies.
    """

    def __init__(self) -> None:
        self.sources: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def __call__(self, response: httpx.Response) -> None:
        label = _SOURCE_LABELS.get(str(response.request.url))
        if label is None:
            return
        body = response.read()
        entry = {
            "url": str(response.request.url),
            "status": response.status_code,
            "fetched_at": format_timestamp(datetime.now(UTC)),
            "sha256": hashlib.sha256(body).hexdigest(),
            "bytes": len(body),
        }
        with self._lock:
            self.sources[label] = entry


def fetch_and_build_snapshot(
    plan: str = DEFAULT_PLAN,
    client: httpx.Client | None = None,
    aa_cache_ttl: float = 0,
) -> Snapshot:
    """Fetch live data from catalogue and docs and build a Snapshot.

    Benchmarks come from Artificial Analysis when ``AA_API_KEY`` is set (using cached
    benchmarks when ``aa_cache_ttl > 0`` and fresh, otherwise fetching live);
    ``aa_cache_ttl=math.inf`` accepts a cache of any age, fetching live on a miss.
    Otherwise ``benchmark_source`` is ``"none"``.
    """
    recorder = _SourceRecorder()
    with client_scope(client) as active_client:
        hooks = active_client.event_hooks
        original_hooks = list(hooks.get("response", []))
        hooks["response"] = [*original_hooks, recorder]
        active_client.event_hooks = hooks
        try:
            return _fetch_and_build(plan, active_client, recorder, aa_cache_ttl=aa_cache_ttl)
        finally:
            hooks = active_client.event_hooks
            hooks["response"] = original_hooks
            active_client.event_hooks = hooks


def _format_error_detail(errors: list[str]) -> str:
    """Format a parenthesized error detail suffix, or empty string if no errors."""
    return f" ({'; '.join(errors)})" if errors else ""


def _fetch_and_build(
    plan: str,
    active_client: httpx.Client,
    recorder: _SourceRecorder,
    *,
    aa_cache_ttl: float = 0,
) -> Snapshot:
    aa_key = os.environ.get("AA_API_KEY")
    cached_result = (
        load_cached_aa_benchmarks_with_age(ttl_seconds=aa_cache_ttl) if aa_cache_ttl > 0 else None
    )
    aa_errors: list[str] = []
    aa_stats: dict[str, Any] = {}
    console_errors: list[str] = []
    with concurrent.futures.ThreadPoolExecutor() as executor:
        fut_cat = executor.submit(fetch_catalogue, client=active_client)
        fut_docs = executor.submit(fetch_docs_mdx, client=active_client)
        fut_models_dev = executor.submit(fetch_models_dev, client=active_client)
        fut_console = executor.submit(
            fetch_console_profiles, client=active_client, errors=console_errors
        )
        fut_aa = (
            executor.submit(
                fetch_aa_benchmarks,
                aa_key,
                client=active_client,
                errors=aa_errors,
                stats=aa_stats,
            )
            if aa_key and cached_result is None
            else None
        )

        models = fut_cat.result()
        docs_text = fut_docs.result()
        models_dev_metadata = fut_models_dev.result()
        console_profiles = fut_console.result()
        fetched_aa = fut_aa.result() if fut_aa is not None else None

    apply_request_estimates(models, console_profiles)

    warnings: list[str] = []
    if console_profiles is None:
        detail = _format_error_detail(console_errors)
        raise ValueError(
            "could not read the console request profiles; refusing to build a snapshot "
            f"without request estimates{detail}"
        )

    aa_benchmarks: dict[str, dict[str, Any]] | None = None
    benchmark_source = "none"
    benchmark_error: str | None = None
    benchmark_stats: dict[str, Any] | None = None
    intelligence_fetched_at: str | None = None

    def _adopt_cached_aa(result: CachedBenchmarks, source: str) -> None:
        nonlocal aa_benchmarks, benchmark_source, benchmark_stats, intelligence_fetched_at
        aa_benchmarks = result.benchmarks
        benchmark_source = source
        intelligence_fetched_at = result.fetched_at
        benchmark_stats = {
            "requests": 0,
            "cache_hit": True,
            "cache_age_seconds": int(result.age_seconds),
        }

    if cached_result is not None:
        _adopt_cached_aa(cached_result, "aa_cache")
    elif aa_key and fetched_aa:
        if aa_stats:
            benchmark_stats = aa_stats
        aa_benchmarks = fetched_aa
        intelligence_fetched_at = format_timestamp(datetime.now(UTC))
        save_cached_aa_benchmarks(aa_benchmarks, fetched_at=intelligence_fetched_at)
        benchmark_source = "aa_live"
    else:
        # Stale-if-error: a failed (or unattempted, e.g. no AA key) live fetch
        # falls back to any cached benchmarks, whatever their age.
        if aa_errors:
            benchmark_error = "; ".join(aa_errors)
        elif not aa_key:
            benchmark_error = "AA_API_KEY is not set"
        else:
            benchmark_error = "no Artificial Analysis benchmarks returned"
        if aa_stats:
            benchmark_stats = aa_stats
        stale = load_cached_aa_benchmarks_with_age(ttl_seconds=math.inf)
        if stale is not None:
            _adopt_cached_aa(stale, "aa_stale")
            print(
                f"{_PROG}: warning: Artificial Analysis fetch failed; using cached benchmarks "
                f"from {stale.fetched_at or 'unknown'} ({format_age(stale.fetched_at)} old): "
                f"{benchmark_error}",
                file=sys.stderr,
            )
        else:
            warnings.append(
                f"Artificial Analysis benchmarks unavailable ({benchmark_error}); "
                "ranking will fail until benchmarks are available"
            )

    return create_snapshot(
        models,
        plan=plan,
        aa_benchmarks=aa_benchmarks,
        models_dev_metadata=models_dev_metadata,
        privacy=parse_privacy(docs_text),
        benchmark_source=benchmark_source,
        benchmark_error=benchmark_error,
        benchmark_error_transient=bool(aa_stats.get("error_transient")),
        benchmark_stats=benchmark_stats,
        intelligence_fetched_at=intelligence_fetched_at,
        warnings=warnings,
        sources=recorder.sources,
    )
