"""Command line interface for opencode-go-model-optimizer."""

import argparse
import json
import math
import os
import sys
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NamedTuple

import httpx

from opencode_go_model_optimizer.cli_parser import (
    PROG as _PROG,
)
from opencode_go_model_optimizer.cli_parser import (
    TIERS as _TIERS,
)
from opencode_go_model_optimizer.cli_parser import _split_prefer_item, parse_args
from opencode_go_model_optimizer.engine.criteria import SelectionCriteria, passes_privacy
from opencode_go_model_optimizer.engine.diff import diff_snapshots
from opencode_go_model_optimizer.engine.pareto import PROFILE_SPECS
from opencode_go_model_optimizer.engine.tiers import (
    BenchmarksUnavailableError,
    TierSelection,
    rank_catalog,
    select_tiers,
)
from opencode_go_model_optimizer.formatters import (
    explain_tiers,
    format_diff_json,
    format_diff_table,
    format_rank_json,
    format_rank_table,
    format_select_all_compact,
    format_select_all_env,
    format_select_all_github_output,
    format_select_all_json,
    format_select_all_table,
    format_select_compact,
    format_select_env,
    format_select_github_output,
    format_select_table,
    select_json_payload,
    settings_payload,
    tier_display_names,
)
from opencode_go_model_optimizer.ingest.artificial_analysis import DEFAULT_AA_CACHE_TTL
from opencode_go_model_optimizer.ingest.http import atomic_write_text
from opencode_go_model_optimizer.ingest.models import (
    DEFAULT_PLAN,
    PLANS,
    NormalizedModel,
    Snapshot,
    SnapshotMetadata,
    effective_plan,
    is_model_available,
)
from opencode_go_model_optimizer.ingest.snapshot import (
    fetch_and_build_snapshot,
    load_cached_snapshot,
    load_snapshot,
    plan_models,
    save_cached_snapshot,
    save_snapshot,
)
from opencode_go_model_optimizer.timestamps import format_age, provenance


def _warn(message: str) -> None:
    """Print a warning-prefixed message to stderr."""
    print(f"{_PROG}: warning: {message}", file=sys.stderr)


def _error(message: str) -> None:
    """Print an error-prefixed message to stderr."""
    print(f"{_PROG}: error: {message}", file=sys.stderr)


def _env_non_negative_int(env_var: str, default: int = 0) -> float:
    """Read a non-negative env int (or ``inf``), warning on invalid values."""
    raw = os.environ.get(env_var)
    if raw is None or raw == "":
        return default
    if raw.strip().lower() in {"inf", "infinity"}:
        return math.inf
    try:
        value = int(raw)
    except ValueError:
        value = -1
    if value < 0:
        _warn(f"invalid {env_var}={raw!r}; using {default}")
        return default
    return value


def _env_cache_ttl() -> float:
    """Read OPENCODE_GO_CACHE_TTL, returning 0 (with a warning) on invalid values."""
    return _env_non_negative_int("OPENCODE_GO_CACHE_TTL")


def _cache_ttl(args: argparse.Namespace) -> float:
    """Return --cache-ttl, falling back to OPENCODE_GO_CACHE_TTL when the flag was omitted."""
    return _env_cache_ttl() if args.cache_ttl is None else args.cache_ttl


def _aa_cache_ttl(args: argparse.Namespace) -> float:
    """Return --aa-cache-ttl, falling back to OPENCODE_GO_AA_CACHE_TTL or 24h default.

    ``OPENCODE_GO_AA_CACHE_TTL=inf`` accepts a cache of any age, fetching live on a miss.
    """
    val = args.aa_cache_ttl
    if val is None:
        return _env_non_negative_int("OPENCODE_GO_AA_CACHE_TTL", default=DEFAULT_AA_CACHE_TTL)
    if val < 0:
        _warn(f"invalid --aa-cache-ttl={val!r}; using {DEFAULT_AA_CACHE_TTL}")
        return DEFAULT_AA_CACHE_TTL
    return val


class LoadedSnapshot(NamedTuple):
    """A snapshot plus where it came from: file, cache, stale-cache, or live."""

    snapshot: Snapshot
    source: str


class PlanSelection(NamedTuple):
    """One requested plan's effective plan, models, criteria and tier selection."""

    plan: str
    models: list[NormalizedModel]
    criteria: SelectionCriteria
    primary: dict[str, str]
    candidates: dict[str, list[str]]
    excluded: list[dict[str, object]]


def _print_snapshot_warnings(snap: Snapshot) -> None:
    """Print each ingest warning to stderr without failing the command."""
    for warning in snap.warnings:
        _warn(warning)


def _format_duration_short(seconds: int) -> str:
    """Format an elapsed duration in seconds cleanly (e.g. '2h 15m' or '<1m')."""
    seconds = max(0, seconds)
    if seconds < 60:
        return "<1m"
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    minutes = rest // 60
    if days:
        return f"{days}d {hours}h"
    if hours:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"


def _print_aa_telemetry(snap: Snapshot) -> None:
    """Print Artificial Analysis request/cache/cooldown telemetry to stderr."""
    if snap.metadata.benchmark_source == "aa_stale":
        return  # the stale-cache warning already carries the full detail
    stats = snap.metadata.benchmark_stats
    if not stats:
        return
    if stats.get("cache_hit"):
        age_str = _format_duration_short(int(stats.get("cache_age_seconds") or 0))
        print(
            f"{_PROG}: Artificial Analysis: cache hit (0 requests; age {age_str})",
            file=sys.stderr,
        )
        return
    if stats.get("cooldown_active"):
        reset_iso = stats.get("ratelimit_reset") or "unknown"
        print(
            f"{_PROG}: Artificial Analysis: 0 requests (cooldown active until {reset_iso})",
            file=sys.stderr,
        )
        return
    parts = [f"{int(stats.get('requests') or 0)} request(s) used"]
    remaining = stats.get("ratelimit_remaining")
    limit = stats.get("ratelimit_limit")
    if remaining is not None and limit is not None:
        parts.append(f"{remaining}/{limit} remaining")
    elif remaining is not None:
        parts.append(f"{remaining} remaining")
    if stats.get("ratelimit_reset"):
        parts.append(f"resets at {stats['ratelimit_reset']}")
    print(f"{_PROG}: Artificial Analysis: {', '.join(parts)}", file=sys.stderr)


class SnapshotUnavailableError(ValueError):
    """Live fetch failed and there is no local cache to fall back to."""


_age = format_age


def _load_or_fetch_snapshot(
    snapshot_path: str | None = None,
    plan: str = DEFAULT_PLAN,
    cache_ttl: int = 0,
    aa_cache_ttl: int = 0,
) -> LoadedSnapshot:
    """Retrieve a snapshot from a file if provided, otherwise fetch/cache live."""
    if snapshot_path:
        return LoadedSnapshot(load_snapshot(snapshot_path), "file")

    if cache_ttl > 0 and (cached := load_cached_snapshot(plan=plan, ttl_seconds=cache_ttl)):
        return LoadedSnapshot(cached, "cache")

    try:
        fetch_kwargs: dict[str, object] = {"plan": plan}
        if aa_cache_ttl > 0:
            fetch_kwargs["aa_cache_ttl"] = aa_cache_ttl
        snap = fetch_and_build_snapshot(**fetch_kwargs)  # type: ignore[arg-type]
    except (httpx.HTTPError, OSError, ValueError) as exc:
        stale = load_cached_snapshot(plan=plan, ttl_seconds=math.inf)
        if stale is None:
            raise SnapshotUnavailableError(
                f"live fetch failed ({type(exc).__name__}: {exc}) and no local cache exists; "
                "pass --snapshot FILE (see the 'fetch' command) or retry when online"
            ) from exc
        _warn(
            f"live fetch failed ({type(exc).__name__}: {exc}); "
            f"using local cache fetched at {stale.opencode_fetched_at} "
            f"({_age(stale.opencode_fetched_at)} old)"
        )
        return LoadedSnapshot(stale, "stale-cache")
    _print_snapshot_warnings(snap)
    _print_aa_telemetry(snap)
    save_cached_snapshot(snap)
    return LoadedSnapshot(snap, "live")


def _loaded_snapshot(args: argparse.Namespace, *, plan: str, path: str | None) -> LoadedSnapshot:
    """Load/fetch a snapshot for an explicit path/plan using args' cache TTLs."""
    return _load_or_fetch_snapshot(
        path,
        plan=plan,
        cache_ttl=_cache_ttl(args),
        aa_cache_ttl=_aa_cache_ttl(args),
    )


def _write_output(content: str, out_path: str | None = None) -> None:
    """Write text to file if specified, otherwise stdout."""
    if out_path:
        p = Path(out_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(p, content + "\n")
    else:
        print(content)


def _parse_preferred_tiers(prefer_list: list[str] | None) -> dict[str, str]:
    """Parse --prefer key=value arguments into a dictionary."""
    preferred: dict[str, str] = {}
    for item in prefer_list or ():
        tier, model_id, has_sep = _split_prefer_item(item)
        if has_sep and tier and model_id:
            preferred[tier] = model_id
    return preferred


def _criteria_from_args(args: argparse.Namespace) -> SelectionCriteria:
    """Build Pareto selection criteria from parsed select/rank arguments."""
    return SelectionCriteria(
        top_n=getattr(args, "top_n", None) or 1,
        preferred_tiers=_parse_preferred_tiers(getattr(args, "prefer", None)),
        skip_models=frozenset(args.skip),
        allow_global_region=args.allow_global_region,
        allow_paid_training=args.allow_paid_training,
        allow_free_training=args.allow_free_training,
        max_retention_days=args.max_retention_days,
        require_zdr=args.require_zdr,
        min_context=args.min_context,
        min_output=args.min_output,
        max_output_cost=args.max_output_cost,
        max_burn=args.max_burn,
        profile=args.profile,
        weights=args.weights,
        price_basis=args.price_basis,
        at=args.at or datetime.now(UTC),
    )


def _preferred_issues(
    models: list[NormalizedModel],
    selection: TierSelection,
    criteria: SelectionCriteria,
) -> list[tuple[str, str, str]]:
    """Return (tier, model_id, reason) for --prefer overrides that did not match."""
    if not criteria.preferred_tiers:
        return []
    candidate_ids = {
        ref for m in selection.models if is_model_available(m) for ref in (m.id, m.full_id)
    }
    privacy_excluded = {
        ref for m in models if not passes_privacy(m, criteria) for ref in (m.id, m.full_id)
    }
    issues: list[tuple[str, str, str]] = []
    for tier, model_id in criteria.preferred_tiers.items():
        if model_id not in candidate_ids:
            reason = "excluded by privacy filters" if model_id in privacy_excluded else "not found"
            issues.append((tier, model_id, reason))
    return issues


def _warn_unmatched_preferred(
    models: list[NormalizedModel],
    selection: TierSelection,
    criteria: SelectionCriteria,
) -> None:
    """Emit stderr warnings for --prefer overrides that did not match an eligible model."""
    for tier, model_id, reason in _preferred_issues(models, selection, criteria):
        _warn(f"preferred model '{model_id}' for tier '{tier}' {reason}; ignoring")


def _enrich_benchmark_error(
    exc: BenchmarksUnavailableError, metadata: SnapshotMetadata
) -> BenchmarksUnavailableError:
    """Attach the snapshot's AA failure detail and classification to the error."""
    detail = metadata.benchmark_error
    message = f"{exc} ({detail})" if detail and detail not in str(exc) else str(exc)
    return BenchmarksUnavailableError(message, transient=metadata.benchmark_error_transient)


def _snapshot_block(loaded: LoadedSnapshot) -> tuple[dict[str, Any], dict[str, Any]]:
    """Provenance stamps and snapshot info shared by the select formatters."""
    snap = loaded.snapshot
    stamps = provenance(snap.opencode_fetched_at, snap.intelligence_fetched_at)
    snapshot_info: dict[str, Any] = {
        "source": loaded.source,
        "benchmark_source": snap.metadata.benchmark_source,
    }
    if snap.metadata.benchmark_error:
        snapshot_info["benchmark_error"] = snap.metadata.benchmark_error
    if snap.metadata.benchmark_stats:
        snapshot_info["benchmark_stats"] = snap.metadata.benchmark_stats
    return stamps, snapshot_info


def _plan_payload(
    primary: dict[str, str],
    *,
    plan: str,
    models: list[NormalizedModel],
    excluded: list[dict[str, object]],
    candidates: dict[str, list[str]],
    names: dict[str, str],
    stamps: dict[str, Any],
    snapshot_info: dict[str, Any],
    explain: bool,
    settings_criteria: SelectionCriteria,
    use_fallbacks: bool,
    explain_criteria: SelectionCriteria,
) -> dict[str, Any]:
    """Build one plan's JSON payload; callers pass criteria/fallback values explicitly."""
    return select_json_payload(
        primary,
        plan=plan,
        provenance=stamps,
        explanations=explain_tiers(primary, models, explain_criteria) if explain else None,
        excluded=excluded if explain else None,
        fallbacks=candidates if use_fallbacks else None,
        names=names,
        snapshot_info=snapshot_info,
        settings=settings_payload(settings_criteria),
    )


def _primary_plan(payloads: dict[str, Any], snap: Snapshot) -> str:
    """Pick the snapshot's plan when present in payloads, else the first payload's plan."""
    return snap.plan if snap.plan in payloads else next(iter(payloads))


def _format_select_output(
    fmt: str,
    loaded: LoadedSnapshot,
    selection: TierSelection,
    criteria: SelectionCriteria,
    plan: str,
    explain: bool,
) -> str:
    """Format tier selection results according to --format."""
    tiers = selection.primary
    fallbacks = selection.candidates if criteria.top_n > 1 else None
    names = tier_display_names(tiers, selection.models)
    stamps, snapshot_info = _snapshot_block(loaded)

    formatters: dict[str, Callable[[], str]] = {
        "json": lambda: json.dumps(
            _plan_payload(
                tiers,
                plan=plan,
                models=selection.models,
                excluded=selection.excluded,
                candidates=selection.candidates,
                names=names,
                stamps=stamps,
                snapshot_info=snapshot_info,
                explain=explain,
                settings_criteria=criteria,
                use_fallbacks=criteria.top_n > 1,
                explain_criteria=criteria,
            ),
            indent=2,
        ),
        "table": lambda: format_select_table(
            tiers,
            selection.models,
            plan=plan,
            explain=explain,
            criteria=criteria,
            provenance=stamps,
        ),
        "env": lambda: format_select_env(
            tiers, fallbacks=fallbacks, names=names, provenance=stamps
        ),
        "github-output": lambda: format_select_github_output(
            tiers, fallbacks=fallbacks, names=names, provenance=stamps
        ),
        "compact": lambda: format_select_compact(tiers, names=names),
    }
    return formatters[fmt]()


def _format_select_all_output(
    fmt: str,
    loaded: LoadedSnapshot,
    selections: dict[str, PlanSelection],
    criteria: SelectionCriteria,
    explain: bool,
) -> str:
    """Format every plan's tier selections according to --format."""
    snap = loaded.snapshot
    stamps, snapshot_info = _snapshot_block(loaded)

    tiers = {name: entry.primary for name, entry in selections.items()}
    names = {
        name: tier_display_names(entry.primary, entry.models) for name, entry in selections.items()
    }
    use_fallbacks = criteria.top_n > 1
    fallbacks = (
        {name: entry.candidates for name, entry in selections.items()} if use_fallbacks else None
    )

    if fmt == "json":
        payloads = {
            name: _plan_payload(
                entry.primary,
                plan=entry.plan,
                models=entry.models,
                excluded=entry.excluded,
                candidates=entry.candidates,
                names=names[name],
                stamps=stamps,
                snapshot_info=snapshot_info,
                explain=explain,
                settings_criteria=criteria,
                use_fallbacks=use_fallbacks,
                explain_criteria=entry.criteria,
            )
            for name, entry in selections.items()
        }
        primary = _primary_plan(payloads, snap)
        return format_select_all_json(payloads, primary_plan=primary)

    if fmt == "table":
        return format_select_all_table(
            {name: (entry.primary, entry.models) for name, entry in selections.items()},
            explain=explain,
            criteria=criteria,
            provenance=stamps,
        )
    if fmt == "env":
        return format_select_all_env(tiers, fallbacks=fallbacks, names=names, provenance=stamps)
    if fmt == "github-output":
        return format_select_all_github_output(
            tiers, fallbacks=fallbacks, names=names, provenance=stamps
        )
    return format_select_all_compact(tiers, names=names)


def _format_all_profiles_output(
    fmt: str,
    loaded: LoadedSnapshot,
    by_profile: dict[str, dict[str, PlanSelection]],
    profiles: tuple[str, ...],
    primary_profile: str,
    single_plan: str | None,
    explain: bool,
) -> str:
    """Format selections for every workload profile (--all-profiles).

    JSON nests each selected plan's profiles under a ``profiles`` key (or, for
    all plans, under every plan entry); table and compact print one section
    per profile. The primary profile's payload stays at the top level.
    """
    if fmt == "json":
        stamps, snapshot_info = _snapshot_block(loaded)

        def payload_of(entry: PlanSelection) -> dict[str, Any]:
            return _plan_payload(
                entry.primary,
                plan=entry.plan,
                models=entry.models,
                excluded=entry.excluded,
                candidates=entry.candidates,
                names=tier_display_names(entry.primary, entry.models),
                stamps=stamps,
                snapshot_info=snapshot_info,
                explain=explain,
                settings_criteria=entry.criteria,
                use_fallbacks=entry.criteria.top_n > 1,
                explain_criteria=entry.criteria,
            )

        if single_plan is not None:
            base = payload_of(by_profile[primary_profile][single_plan])
            base["profiles"] = {
                profile: payload_of(by_profile[profile][single_plan]) for profile in profiles
            }
            return json.dumps(base, indent=2)
        payloads = {name: payload_of(entry) for name, entry in by_profile[primary_profile].items()}
        all_payloads = {
            profile: {name: payload_of(entry) for name, entry in by_profile[profile].items()}
            for profile in profiles
        }
        snap = loaded.snapshot
        primary_plan = _primary_plan(payloads, snap)
        return format_select_all_json(payloads, primary_plan=primary_plan, profiles=all_payloads)

    sections = []
    for profile in profiles:
        selections = by_profile[profile]
        criteria = next(iter(selections.values())).criteria
        if single_plan is not None:
            entry = selections[single_plan]
            out = _format_select_output(fmt, loaded, entry, criteria, entry.plan, explain)
        else:
            out = _format_select_all_output(fmt, loaded, selections, criteria, explain)
        sections.append(f"Profile: {profile}\n{out}")
    return "\n\n".join(sections)


def _prepare_selection_context(
    args: argparse.Namespace,
) -> tuple[LoadedSnapshot, list[NormalizedModel], str, SelectionCriteria]:
    """Load an AA-enabled snapshot, apply its effective plan, and build Pareto criteria."""
    loaded = _loaded_snapshot(args, plan=args.plan, path=args.snapshot)
    snap = loaded.snapshot
    plan = effective_plan(snap.plan, args.plan, snap.models)
    models = plan_models(snap.models, plan)
    criteria = replace(_criteria_from_args(args), plan=plan)
    return loaded, models, plan, criteria


def _prepare_selections(
    args: argparse.Namespace,
) -> tuple[LoadedSnapshot, dict[str, dict[str, PlanSelection]], tuple[str, ...], SelectionCriteria]:
    """Load one snapshot and select every requested plan under each profile."""
    loaded = _loaded_snapshot(args, plan=args.plan or DEFAULT_PLAN, path=args.snapshot)
    snap = loaded.snapshot
    base_criteria = _criteria_from_args(args)
    profiles = tuple(PROFILE_SPECS) if getattr(args, "all_profiles", False) else (args.profile,)
    requested_plans = PLANS if args.plan is None else (args.plan,)
    by_profile: dict[str, dict[str, PlanSelection]] = {}
    preferred_issues: dict[tuple[str, str, str, str], list[str]] = {}
    for profile in profiles:
        selections: dict[str, PlanSelection] = {}
        for requested_plan in requested_plans:
            plan = effective_plan(snap.plan, requested_plan, snap.models)
            models = plan_models(snap.models, plan)
            criteria = replace(base_criteria, plan=plan, profile=profile)
            try:
                selection = select_tiers(models, criteria)
            except BenchmarksUnavailableError as exc:
                raise _enrich_benchmark_error(exc, snap.metadata) from exc
            for issue in _preferred_issues(models, selection, criteria):
                preferred_issues.setdefault((*issue, profile), []).append(requested_plan)
            selections[requested_plan] = PlanSelection(
                plan,
                selection.models,
                criteria,
                selection.primary,
                selection.candidates,
                selection.excluded,
            )
        by_profile[profile] = selections
    multi_profile = len(profiles) > 1
    for (tier, model_id, reason, profile), plan_names in preferred_issues.items():
        suffix = f" for profile '{profile}'" if multi_profile else ""
        if len(plan_names) < len(requested_plans):
            label = "plan" if len(plan_names) == 1 else "plans"
            suffix += f" for {label} " + ", ".join(f"'{name}'" for name in plan_names)
        _warn(f"preferred model '{model_id}' for tier '{tier}' {reason}{suffix}; ignoring")
    return loaded, by_profile, profiles, base_criteria


def _finish_select(out_str: str, args: argparse.Namespace, empty_labels: list[str]) -> int:
    """Write select output, then report empty tiers under --strict (exit 3 when any)."""
    _write_output(out_str, args.output)
    if args.strict and empty_labels:
        _error(f"no model available for tier(s): {', '.join(empty_labels)}")
        return 3
    return 0


def handle_select(args: argparse.Namespace) -> int:
    """Handle the 'select' command."""
    if getattr(args, "all_profiles", False):
        loaded, by_profile, profiles, _ = _prepare_selections(args)
        out = _format_all_profiles_output(
            args.format, loaded, by_profile, profiles, args.profile, args.plan, args.explain
        )
        empty = [
            f"{profile}:{plan}:{tier}"
            for profile, selections in by_profile.items()
            for plan, entry in selections.items()
            for tier in _TIERS
            if not entry.primary.get(tier)
        ]
        return _finish_select(out, args, empty)

    if args.plan is None:
        loaded, by_profile, _, criteria = _prepare_selections(args)
        selections = by_profile[args.profile]
        out = _format_select_all_output(
            args.format,
            loaded=loaded,
            selections=selections,
            criteria=criteria,
            explain=args.explain,
        )
        empty = [
            f"{plan}:{tier}"
            for plan, entry in selections.items()
            for tier in _TIERS
            if not entry.primary.get(tier)
        ]
        return _finish_select(out, args, empty)

    loaded, models, plan, criteria = _prepare_selection_context(args)
    snap = loaded.snapshot
    try:
        selection = select_tiers(models, criteria)
    except BenchmarksUnavailableError as exc:
        raise _enrich_benchmark_error(exc, snap.metadata) from exc
    _warn_unmatched_preferred(models, selection, criteria)

    out = _format_select_output(
        args.format,
        loaded=loaded,
        selection=selection,
        criteria=criteria,
        plan=plan,
        explain=args.explain,
    )
    empty = [t for t in _TIERS if not selection.primary.get(t)]
    return _finish_select(out, args, empty)


def handle_rank(args: argparse.Namespace) -> int:
    """Handle the 'rank' command."""
    loaded, models, _, criteria = _prepare_selection_context(args)
    snap = loaded.snapshot
    try:
        ranked = rank_catalog(models, criteria)
    except BenchmarksUnavailableError as exc:
        raise _enrich_benchmark_error(exc, snap.metadata) from exc
    stamps = provenance(snap.opencode_fetched_at, snap.intelligence_fetched_at)
    out = (
        format_rank_json(ranked, stamps)
        if args.format == "json"
        else format_rank_table(ranked, stamps)
    )
    _write_output(out, args.output)
    return 0


def handle_diff(args: argparse.Namespace) -> int:
    """Handle the 'diff' command."""
    target_plan = args.plan
    old_snap = load_snapshot(args.old)
    new_snap = _loaded_snapshot(args, plan=target_plan, path=args.new).snapshot
    try:
        diff = diff_snapshots(
            old_snap,
            new_snap,
            plan=target_plan,
            profile=args.profile,
        )
    except BenchmarksUnavailableError as exc:
        raise _enrich_benchmark_error(exc, new_snap.metadata) from exc
    out = format_diff_json(diff) if args.format == "json" else format_diff_table(diff)
    _write_output(out, args.output)
    return 2 if args.fail_on_change and diff.has_changes() else 0


def handle_fetch(args: argparse.Namespace) -> int:
    """Handle the 'fetch' command."""
    target_plan = args.plan
    aa_ttl = _aa_cache_ttl(args)
    snap = fetch_and_build_snapshot(
        plan=target_plan,
        **({"aa_cache_ttl": aa_ttl} if aa_ttl > 0 else {}),  # type: ignore[arg-type]
    )
    _print_snapshot_warnings(snap)
    _print_aa_telemetry(snap)
    save_snapshot(snap, args.out)
    print(
        f"{_PROG}: saved snapshot with {len(snap.models)} models for plan '{target_plan}' to {args.out}",
        file=sys.stderr,
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    args = parse_args(argv)
    if not args.command:
        print(f"{_PROG}: use --help for usage information", file=sys.stderr)
        return 0

    handlers: dict[str, Callable[[argparse.Namespace], int]] = {
        "select": handle_select,
        "rank": handle_rank,
        "diff": handle_diff,
        "fetch": handle_fetch,
    }
    handler = handlers.get(args.command)
    if handler is None:
        return 0

    def report_error(exc: BaseException) -> None:
        message = " ".join(f"{type(exc).__name__}: {exc}".split())
        _error(message)

    try:
        return handler(args)
    except KeyboardInterrupt:
        return 130
    except BenchmarksUnavailableError as exc:
        # A transient AA outage is a neutral outcome, not a broken optimizer run.
        report_error(exc)
        return 4 if exc.transient else 1
    except (OSError, ValueError, httpx.HTTPError) as exc:
        # ValueError covers pydantic ValidationError and JSON decode errors.
        report_error(exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
