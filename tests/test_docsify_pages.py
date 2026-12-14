"""Tests for Docsify site files, CI workflow, and Renovate custom managers regex matching."""

import functools
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from tests.conftest import js_regex

_ROOT = Path(__file__).resolve().parents[1]


@functools.cache
def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_docsify_files_exist() -> None:
    docs_dir = _ROOT / "docs"
    assets_dir = docs_dir / "assets"
    assert (docs_dir / ".nojekyll").is_file()
    assert (docs_dir / "_sidebar.md").is_file()
    assert (docs_dir / "_404.md").is_file()
    assert not (docs_dir / "picks.md").exists()
    assert (docs_dir / "_home.md").is_file()
    assert (docs_dir / "getting-started.md").is_file()
    assert (docs_dir / "analysis.md").is_file()
    assert (docs_dir / "data.md").is_file()
    assert (docs_dir / "index.html").is_file()
    for page in (
        "how-to/consume-published-json.md",
        "how-to/choose-models-for-a-workload.md",
        "how-to/enforce-privacy.md",
        "how-to/snapshots.md",
        "how-to/automate-in-ci.md",
        "reference/cli.md",
        "reference/outputs.md",
        "explanation/tier-selection.md",
        "explanation/data-sources.md",
    ):
        assert (docs_dir / page).is_file()
    assert (_ROOT / "CONTRIBUTING.md").is_file()
    assert (assets_dir / "theme.css").is_file()
    assert (assets_dir / "mark.svg").is_file()
    assert (assets_dir / "favicon.svg").is_file()

    index_content = (docs_dir / "index.html").read_text(encoding="utf-8")
    sidebar_content = (docs_dir / "_sidebar.md").read_text(encoding="utf-8")
    data_content = (docs_dir / "data.md").read_text(encoding="utf-8")
    home_content = (docs_dir / "_home.md").read_text(encoding="utf-8")
    architecture_content = (_ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    theme_content = (assets_dir / "theme.css").read_text(encoding="utf-8")
    assert "window.$docsify" in index_content
    assert "name: 'OpenCode Go Optimizer'" in index_content
    assert "nameLink: '#/'" in index_content
    assert "notFoundPage: '_404.md'" in index_content
    assert "assets/theme.css" in index_content
    assert "{{REPO_URL}}" in index_content
    assert "{{REPO_URL}}" in sidebar_content
    assert not re.search(r"\{\{ISSUES_[A-Z_]+\}\}", index_content + sidebar_content + data_content)
    assert "GitHub Issue" not in home_content
    assert "run-optimizer.yml" not in home_content
    assert "Publishing pipeline" in architecture_content
    assert "Scheduled CI (run-optimizer.yml)" in architecture_content
    assert "select.json" not in sidebar_content
    assert "/data.md" in sidebar_content
    assert "homepage: '_home.md'" in index_content
    assert "loadSidebar: true" in index_content
    assert "relativePath: true" in index_content
    assert "alias:" in index_content
    assert "auto2top: true" in index_content
    assert "maxLevel: 4" in index_content
    assert "subMaxLevel" not in index_content
    assert "search:" in index_content
    assert "copyCode:" in index_content
    assert "pagination:" in index_content
    assert "docsify@5.1.0" in index_content
    assert "docsify-copy-code@3.0.2" in index_content
    assert "mermaid@" in index_content
    assert "window.mermaid.run" in index_content
    assert 'name="referrer" content="strict-origin-when-cross-origin"' in index_content
    assert 'crossorigin="anonymous"' in index_content
    assert "enhancePlanTabs" in index_content
    assert "enhanceHomePicks" in index_content
    assert "select.json" in index_content
    assert "updateTableFades" in index_content
    assert "data-plan-tabs" in index_content
    assert "@media (prefers-color-scheme: dark)" in theme_content
    assert ".table-wrap--wide" in theme_content
    assert ".plan-tab" in theme_content
    assert ".plan-tab-panel" in theme_content
    assert ".plan-panel-title" in theme_content
    assert ".home-picks" in theme_content


def test_renovate_custom_manager_matches_cdn_urls_and_setup_uv() -> None:
    renovate_path = _ROOT / ".github" / "renovate.json"
    assert renovate_path.is_file()
    renovate_text = _text(renovate_path)
    renovate_data = json.loads(renovate_text)

    # Ensure customManager uses standard (?<depName>...) and (?<currentValue>...) syntax (not python ?P<)
    assert "(?<depName>" in renovate_text
    assert "(?<currentValue>" in renovate_text
    assert "(?P<depName>" not in renovate_text
    assert "(?P<currentValue>" not in renovate_text

    custom_managers = renovate_data.get("customManagers", [])
    assert len(custom_managers) >= 2

    cdn_manager = None
    uv_manager = None
    for cm in custom_managers:
        if cm.get("customType") == "regex":
            patterns = cm.get("managerFilePatterns", [])
            for p in patterns:
                if "index.html" in p or "index" in p:
                    cdn_manager = cm
                elif "action.yml" in p or "yaml" in p or "setup-env" in p:
                    uv_manager = cm

    assert cdn_manager is not None, "Renovate custom manager for docs/index.html not found"
    assert uv_manager is not None, "Renovate custom manager for setup-uv not found"

    # Test uv action customManager regex against action.yml
    uv_match_strings = uv_manager.get("matchStrings", [])
    assert len(uv_match_strings) > 0
    py_uv_regex = js_regex(uv_match_strings[0])

    action_path = _ROOT / ".github" / "actions" / "setup-env" / "action.yml"
    assert action_path.is_file()
    action_text = _text(action_path)
    m = py_uv_regex.search(action_text)
    assert m is not None, "setup-uv customManager regex did not match action.yml!"
    assert m.group("currentValue") == "0.13.7"

    match_strings = cdn_manager.get("matchStrings", [])
    assert len(match_strings) > 0

    index_html_path = _ROOT / "docs" / "index.html"
    index_content = _text(index_html_path)

    # Find all jsDelivr npm URLs in docs/index.html
    jsdelivr_urls = re.findall(r"https://cdn\.jsdelivr\.net/npm/[^\s\"']+", index_content)
    assert len(jsdelivr_urls) >= 10, f"Expected at least 10 jsDelivr URLs, got {len(jsdelivr_urls)}"

    # Convert JS named capture group (?<name>...) to Python (?P<name>...) for testing with re
    regexes = [js_regex(ms) for ms in match_strings]

    for url in jsdelivr_urls:
        matched = False
        dep_name = None
        current_value = None
        for rx in regexes:
            m = rx.search(url)
            if m:
                matched = True
                dep_name = m.group("depName")
                current_value = m.group("currentValue")
                break
        assert matched, (
            f"CDN URL {url} did not match any customManager regex in .github/renovate.json!"
        )
        assert dep_name, f"Matched depName is empty for {url}"
        assert current_value, f"Matched currentValue is empty for {url}"
        # Ensure version looks like semver (e.g. 5.1.0, 3.0.2, etc.)
        assert re.match(r"^\d+\.\d+\.\d+", current_value), (
            f"Version {current_value} for {dep_name} does not look like semver"
        )


def test_workflow_has_pages_and_pr_comment() -> None:
    workflow_path = _ROOT / ".github" / "workflows" / "run-optimizer.yml"
    assert workflow_path.is_file()
    workflow_text = _text(workflow_path)

    pr_ci_path = _ROOT / ".github" / "workflows" / "pr-ci.yml"
    assert pr_ci_path.is_file()
    pr_ci_text = _text(pr_ci_path)

    ci_path = _ROOT / ".github" / "workflows" / "ci.yml"
    assert ci_path.is_file()
    ci_text = _text(ci_path)

    # Permissions
    assert "pull-requests: write" in pr_ci_text
    assert "pull-requests: write" in ci_text
    # PRs get a dedicated neutral Pareto check so exit 4 does not hide other failures.
    # On main an exit-4 AA outage still fails the run.
    assert "checks: write" in pr_ci_text
    assert "scripts/pareto_check.py" in pr_ci_text
    assert "Pareto check run" in pr_ci_text

    # Triggers and jobs structure
    # A PR run must only contain jobs that can actually run on a PR: the PR
    # trigger lives in pr-ci.yml, and run-optimizer.yml must not carry
    # PR-triggered paths that would render as skipped jobs on every PR. The
    # optimizer-output job is PR-safe by design: it degrades to a
    # no-benchmarks run when repository secrets (1Password) are unavailable,
    # e.g. on fork PRs.
    assert "pull_request:" in pr_ci_text
    assert "push:" in workflow_text
    assert "schedule:" in workflow_text
    assert "pull_request:" not in workflow_text
    assert "if: github.event_name != 'pull_request'" not in workflow_text
    assert "uses: ./.github/workflows/ci.yml" in pr_ci_text
    assert "uses: ./.github/workflows/ci.yml" in workflow_text
    assert "needs: test" in workflow_text
    assert "live-tests:" in workflow_text
    live_block = workflow_text.split("live-tests:", 1)[1].split("optimize:", 1)[0]
    assert (
        "github.event_name == 'schedule' || github.event_name == 'workflow_dispatch'" in live_block
    )
    assert "continue-on-error: true" in live_block
    assert "uv run pytest tests/live -m live" in live_block
    # Reusable workflows fail at startup when the caller does not grant every
    # permission the called workflow declares. ci.yml declares this for its
    # PR-comment step, which is skipped for push/schedule runs.
    assert "pull-requests: write" in workflow_text

    # PR CI runs one Pareto-only select and posts its output as a single comment.
    assert "optimizer-output:" in pr_ci_text
    assert "needs: test" in pr_ci_text
    assert "Detect 1Password configuration" in pr_ci_text
    assert "Load AA API key from 1Password" in pr_ci_text
    assert "1password/load-secrets-action@v5" in pr_ci_text
    # PR CI is cache-first: any-age cache, live on a miss, then save the fresh cache.
    assert "Restore Artificial Analysis cache" in pr_ci_text
    assert "Restore Artificial Analysis cooldown state" in pr_ci_text
    assert "Save Artificial Analysis cache" in pr_ci_text
    assert "Save Artificial Analysis cooldown state" in pr_ci_text
    assert 'OPENCODE_GO_AA_CACHE_TTL: "inf"' in pr_ci_text
    pr_fetch_block = pr_ci_text.split("Fetch snapshot", 1)[1].split("Run optimizer", 1)[0]
    assert 'OPENCODE_GO_AA_CACHE_TTL: "inf"' in pr_fetch_block
    assert "--allow-fallback" not in pr_ci_text
    assert "--mode" not in pr_ci_text
    assert "--format json --explain" in pr_ci_text
    assert "--allow-global-region --allow-free-training" in pr_ci_text
    assert "continue-on-error: true" in pr_ci_text
    assert "Render optimizer output comment" in pr_ci_text
    assert "scripts/render_optimizer_issue.py" in pr_ci_text
    assert "--select-json out/select.json" in pr_ci_text
    assert "--select-stderr out/select.err" in pr_ci_text
    assert "--select-status" in pr_ci_text
    assert "--snapshot-json out/snapshot.json" in pr_ci_text
    assert "--pareto" not in pr_ci_text
    assert "--allowance" not in pr_ci_text
    assert "optimizer-output-comment:commit=" in pr_ci_text
    assert "Post or update PR comment with optimizer output" in pr_ci_text
    assert "Fail if the optimizer run failed" in pr_ci_text
    # Exit 4 alone must leave the PR job green; anything else still fails.
    assert "steps.optimizer.outputs.select_status != '4'" in pr_ci_text

    # PR comment in ci.yml
    assert "Render CI results comment" in ci_text
    assert "if: always()" in ci_text
    assert "scripts/render_optimizer_issue.py" in ci_text

    assert "pages: read" in workflow_text
    # The explanatory comment names the permissions held by publish-pages.yml;
    # only active workflow configuration must omit the OIDC token grant here.
    workflow_without_comments = "\n".join(
        line for line in workflow_text.splitlines() if not line.lstrip().startswith("#")
    )
    assert "id-token: write" not in workflow_without_comments
    # Only the dedicated monitor job holds issues: write.
    monitor_block = workflow_text.split("monitor-aa:", 1)[1]
    assert "issues: write" in monitor_block
    optimize_block = workflow_text.split("optimize:", 1)[1].split("monitor-aa:", 1)[0]
    assert "issues: write" not in optimize_block
    assert "contents: read" in workflow_text

    assert "github-pages" not in workflow_text
    assert "steps.deployment" not in workflow_text

    assert "Configure GitHub Pages" in workflow_text
    assert "Upload Docsify site artifact" in workflow_text

    # One Pareto-only pipeline stages and publishes the shared snapshot.
    assert "id: pages" in workflow_text
    assert "SITE_URL: ${{ steps.pages.outputs.base_url }}" in workflow_text
    assert "--site-url" in workflow_text
    assert "--data-output out/data.md" in workflow_text
    assert "--models-output out/models.json" in workflow_text
    assert "uv run opencode-go-model-optimizer fetch" in workflow_text
    assert "Restore Artificial Analysis cache" in workflow_text
    assert "Save Artificial Analysis cache" in workflow_text
    assert "Restore Artificial Analysis cooldown state" in workflow_text
    assert "Save Artificial Analysis cooldown state" in workflow_text
    # Both workflows share one key scheme and only save after a successful live
    # fetch; restore-keys by prefix let the newest successful fetch win.
    for text in (pr_ci_text, workflow_text):
        assert "CACHE_ONLY" not in text
        assert "aa_day" not in text
        for prefix, key, restore in (
            (
                "aa-benchmarks-v2",
                "key: aa-benchmarks-v2-${{ github.run_id }}",
                "aa-benchmarks-v2-",
            ),
            ("aa-ratelimit-v1", "key: aa-ratelimit-v1-${{ github.run_id }}", "aa-ratelimit-v1-"),
        ):
            key_lines = [line.strip() for line in text.splitlines() if prefix in line]
            assert key_lines and all("hashFiles" not in line for line in key_lines)
            assert any(line.startswith(key) for line in key_lines)
            assert restore in key_lines
        save_block = text.split("Save Artificial Analysis cache", 1)[1].split(
            "uses: actions/cache/save", 1
        )[0]
        assert "benchmark_source == 'aa_live'" in save_block
    assert "refresh_aa" not in workflow_text
    assert "--mode " not in workflow_text
    assert "--allow-fallback" not in workflow_text
    # Every non-push trigger fetches AA live; pushes reuse the cache.
    fetch_block = workflow_text.split("Fetch snapshot for this run", 1)[1].split(
        "Save Artificial Analysis cache", 1
    )[0]
    assert '"$EVENT_NAME" != "push"' in fetch_block
    assert 'OPENCODE_GO_AA_CACHE_TTL="0"' in fetch_block
    assert '"86400"' in fetch_block
    assert "out/site/select.json" in workflow_text
    assert "--format json --explain --top-n 3" in workflow_text
    select_block = workflow_text.split("The consumer endpoint", 1)[1].split(
        'if [[ "$optimizer_status" -eq 0 ]]', 1
    )[0]
    # The published collection is the default all-plan select; per-plan files are aliases.
    assert 'select "${snapshot_args[@]}"' in select_block
    assert '--plan "$OPTIMIZER_PLAN"' not in select_block
    assert "jq -e --arg p" in workflow_text
    assert ".plans[$p]" in workflow_text
    assert "out/snapshot.json" in workflow_text
    assert "out/site/snapshot.json" in workflow_text
    assert "cp -a out/plans out/site/plans" in workflow_text
    assert "cp out/models.json out/site/models.json" in workflow_text
    assert "cp out/free-matrix.json out/site/free-matrix.json" in workflow_text
    assert "out/site/full-output.txt" in workflow_text
    assert "out/site/fetch-log.txt" in workflow_text
    assert "out/site/data.md" in workflow_text
    assert workflow_text.index("Configure GitHub Pages") < workflow_text.index("Run optimizer\n")
    assert "Open, update or close the AA-failure issue" in workflow_text
    assert "scripts/aa_failure_issue.py" in workflow_text
    assert "github.ref == 'refs/heads/main'" in workflow_text
    assert "always() && github.ref" in workflow_text
    assert 'cat out/issue.md >> "$GITHUB_STEP_SUMMARY"' in workflow_text
    assert "--readme-output" not in workflow_text
    # docs/ is copied before the run report pages are rendered into it.
    assert workflow_text.index("cp -a docs/. out/site/") < workflow_text.index(
        "uv run python scripts/render_optimizer_issue.py"
    )
    assert "select.json is missing one or more plans" in workflow_text
    assert "cp CONTRIBUTING.md out/site/CONTRIBUTING.md" in workflow_text
    assert "cp LICENSE out/site/LICENSE.md" in workflow_text
    assert "out/site/usage.md" not in workflow_text
    assert "cp README.md out/site" not in workflow_text
    assert "steps.optimizer.outputs.optimizer_status == '0'" in workflow_text
    assert workflow_text.index("Upload Docsify site artifact") < workflow_text.index(
        "Fail if the optimizer failed"
    )
    # On main an exit-4 AA outage still fails the run and blocks deployment.
    assert "optimizer_status != '0'" in workflow_text

    assert "actions/configure-pages@v6" in workflow_text

    pages_path = _ROOT / ".github" / "workflows" / "publish-pages.yml"
    assert pages_path.is_file()
    pages_text = _text(pages_path)
    assert 'workflows: ["Run Optimizer"]' in pages_text
    assert "types: [completed]" in pages_text
    assert "workflow_dispatch:" in pages_text
    assert "github.event.workflow_run.conclusion == 'success'" in pages_text
    assert "github.event.workflow_run.conclusion == 'failure'" not in pages_text
    assert "has_artifact" in pages_text
    assert "pages: write" in pages_text
    assert "id-token: write" in pages_text
    assert "name: github-pages" in pages_text
    assert "${{ steps.deployment.outputs.page_url }}" in pages_text
    assert "name: docs-site" in pages_text
    assert "actions/download-artifact@v8" in pages_text
    assert "actions/upload-pages-artifact@v5" in pages_text
    assert "actions/deploy-pages@v5" in pages_text
    assert "Deploy to GitHub Pages" in pages_text

    # Check generation of analysis.md and the all-plan/rank JSON set.
    assert "out/site/analysis.md" in workflow_text
    assert "--rank-json out/rank.json" in workflow_text
    assert "--select-json out/site/select.json" in workflow_text
    assert "--plan-json" in workflow_text
    assert "--free-matrix-json" in workflow_text
    assert "--charts-dir out/charts" in workflow_text
    assert "out/site/charts" in workflow_text

    # Check DRY staging commands and repository-only placeholder replacement.
    assert "out/site" in workflow_text
    assert "sed -i" in workflow_text
    assert "{{REPO_URL}}" in workflow_text
    assert not re.search(r"\{\{ISSUES_[A-Z_]+\}\}", workflow_text)


def test_docsify_analysis_page_and_sidebar() -> None:
    docs_dir = _ROOT / "docs"
    analysis_md = docs_dir / "analysis.md"
    assert analysis_md.is_file()
    text = analysis_md.read_text(encoding="utf-8")
    assert "Live Pareto Analysis & Catalog" in text

    sidebar_md = docs_dir / "_sidebar.md"
    assert sidebar_md.is_file()
    sidebar_text = sidebar_md.read_text(encoding="utf-8")
    assert "- [Home](/_home.md)" in sidebar_text
    assert "picks.md" not in sidebar_text
    assert "analysis.md" in sidebar_text
    assert "data.md" in sidebar_text
    for artifact in (
        "select.json",
        "rank.json",
        "models.json",
        "plans/go.json",
        "snapshot.json",
        "free-matrix.json",
    ):
        assert artifact not in sidebar_text
    assert "pareto/" not in sidebar_text
    assert "allowance/" not in sidebar_text
    assert "getting-started.md" in sidebar_text
    assert "how-to/consume-published-json.md" in sidebar_text
    assert "how-to/snapshots.md" in sidebar_text
    assert "reference/cli.md" in sidebar_text
    assert "reference/outputs.md" in sidebar_text
    assert "explanation/tier-selection.md" in sidebar_text
    assert "CONTRIBUTING.md" in sidebar_text
    for placeholder in ("data.md",):
        assert "paired Pareto and Allowance" not in (docs_dir / placeholder).read_text(
            encoding="utf-8"
        )


def test_docs_clean_hardcoded_examples() -> None:
    readme_text = (_ROOT / "README.md").read_text(encoding="utf-8")
    assert "2026-11-16" not in readme_text
    assert "Gemini 4 Argon" not in readme_text
    assert "Worked example (live" not in readme_text
    assert "analysis.md" not in readme_text
    assert "## Options" not in readme_text
    assert "## Exit codes" not in readme_text
    assert "reference/cli" in readme_text
    assert "```mermaid" in readme_text
    assert "flowchart LR" in readme_text

    tier_text = (_ROOT / "docs" / "explanation" / "tier-selection.md").read_text(encoding="utf-8")
    assert "```mermaid" in tier_text
    assert "flowchart TD" in tier_text


def test_relative_doc_links_resolve() -> None:
    pages = [_ROOT / "README.md", _ROOT / "CONTRIBUTING.md"]
    for section in ("how-to", "reference", "explanation"):
        pages.extend(sorted((_ROOT / "docs" / section).rglob("*.md")))

    link_re = re.compile(r"(?<!!)\[[^\]]*\]\(([^)]+)\)")
    for page in pages:
        for raw in link_re.findall(page.read_text(encoding="utf-8")):
            target = raw.split(" ", 1)[0].strip("<>")
            # "{{...}}" targets (e.g. {{REPO_URL}}) are substituted when the
            # site is published/rendered, so they are not repo files.
            if not target or target.startswith(("#", "http://", "https://", "mailto:", "{{")):
                continue
            target = target.split("#", 1)[0].split("?", 1)[0]
            if not target:
                continue
            resolved = (page.parent / target).resolve()
            assert resolved.exists(), f"{page.relative_to(_ROOT)} links to missing file: {target}"


def test_composite_action_and_hardening() -> None:
    action_path = _ROOT / ".github" / "actions" / "setup-env" / "action.yml"
    assert action_path.is_file()
    action_text = _text(action_path)
    assert "astral-sh/setup-uv" in action_text
    assert "uv sync --locked" in action_text
    assert "cache-python: true" in action_text
    assert "actions/cache@v6" in action_text

    ci_path = _ROOT / ".github" / "workflows" / "ci.yml"
    optimizer_path = _ROOT / ".github" / "workflows" / "run-optimizer.yml"
    pr_ci_path = _ROOT / ".github" / "workflows" / "pr-ci.yml"

    for path in (ci_path, optimizer_path, pr_ci_path):
        assert path.is_file()
        text = _text(path)
        assert "./.github/actions/setup-env" in text

    # Verify permissions in run-optimizer.yml. Its optimize job never runs on a PR,
    # but its test job calls ci.yml, which declares pull-requests: write for the
    # PR-comment step; reusable workflows fail at startup without that grant.
    optimizer_text = _text(optimizer_path)
    assert "pull-requests: write" in optimizer_text
    assert "issues: write" in optimizer_text.split("monitor-aa:", 1)[1]

    pr_ci_text = _text(_ROOT / ".github" / "workflows" / "pr-ci.yml")
    assert "pull-requests: write" in pr_ci_text

    # Verify continue-on-error in ci.yml
    ci_text = _text(ci_path)
    assert "continue-on-error: true" in ci_text
    assert "Fail if any CI check failed" in ci_text


def test_no_hardcoded_personal_or_repo_identifiers() -> None:
    dirs_to_check = ["docs", "scripts", ".github", "src", "tests"]
    files_to_check = ["pyproject.toml", "README.md", "CONTRIBUTING.md"]

    forbidden_patterns = [
        re.compile(
            r"github\.com/(?!example/)[a-zA-Z0-9_-]+/(?:ogmo|opencode-go-model-optimizer)",
            re.IGNORECASE,
        ),
        re.compile(
            r"https?://(?!example\.github\.io)[a-zA-Z0-9-]+\.github\.io/[a-zA-Z0-9_-]+",
            re.IGNORECASE,
        ),
        re.compile(
            r"raw\.githubusercontent\.com/(?!<owner>/|anomalyco/)[a-zA-Z0-9_-]+/", re.IGNORECASE
        ),
        re.compile(r"authors\s*=\s*\[\s*\{\s*name\s*=", re.IGNORECASE),
    ]

    # Past/former owner logins, checked separately below. Split so this file
    # does not itself match the patterns it defines; URL patterns above
    # cannot self-match because their escaped literals differ from the text
    # they match.
    owner_patterns = [
        re.compile("dbens" + "mith", re.IGNORECASE),
        re.compile("ogm" + "odev", re.IGNORECASE),
    ]

    all_paths = []
    for d in dirs_to_check:
        d_path = _ROOT / d
        if d_path.is_dir():
            all_paths.extend(
                [
                    f
                    for f in d_path.rglob("*")
                    if f.is_file()
                    and f.suffix in (".py", ".yml", ".yaml", ".json", ".md", ".html", ".sh", "")
                ]
            )
    for f_name in files_to_check:
        f_path = _ROOT / f_name
        if f_path.is_file():
            all_paths.append(f_path)

    for f in all_paths:
        content = f.read_text(encoding="utf-8", errors="ignore")
        for pat in forbidden_patterns:
            m = pat.search(content)
            assert m is None, (
                f"Found hardcoded personal/repo identifier matching pattern {pat.pattern} in {f}"
            )
        # The canonical upstream may be named when identifying a repository
        # to fork; `gh` resolves the fork owner from the authenticated user,
        # so fork-command lines need no owner placeholder.
        fork_exempt = "\n".join(line for line in content.splitlines() if "gh repo fork" not in line)
        for pat in owner_patterns:
            m = pat.search(fork_exempt)
            assert m is None, (
                f"Found hardcoded personal/repo identifier matching pattern {pat.pattern} in {f}"
            )


def test_no_interpolation_in_run_blocks_and_valid_multiline_indent() -> None:
    ci_path = _ROOT / ".github" / "workflows" / "ci.yml"
    optimizer_path = _ROOT / ".github" / "workflows" / "run-optimizer.yml"
    pages_path = _ROOT / ".github" / "workflows" / "publish-pages.yml"
    action_path = _ROOT / ".github" / "actions" / "setup-env" / "action.yml"
    pr_ci_path = _ROOT / ".github" / "workflows" / "pr-ci.yml"

    for path in (ci_path, optimizer_path, pages_path, action_path, pr_ci_path):
        assert path.is_file()
        text = _text(path)
        run_indent: int | None = None
        for lineno, line in enumerate(text.splitlines(), 1):
            stripped = line.strip()
            indent = len(line) - len(line.lstrip(" "))
            if run_indent is not None:
                if not stripped:
                    continue
                # Any non-empty line in a YAML block scalar must stay indented past `run: |`,
                # unless the YAML block scalar has ended at a sibling/parent key.
                if indent <= run_indent:
                    assert (
                        stripped.startswith("- ")
                        or stripped.startswith("#")
                        or stripped.endswith(":")
                        or re.match(r"^[A-Za-z0-9_-]+:\s*", stripped) is not None
                    ), f"Unindented line inside `run: |` block of {path.name}:{lineno}: {line!r}"
                    run_indent = None
                else:
                    assert "${{" not in line, (
                        f"Found ${{ }} in run block of {path.name}:{lineno}: {line}"
                    )
                    continue
            if stripped.startswith("run: |"):
                run_indent = indent
            elif stripped.startswith("run:"):
                assert "${{" not in line, (
                    f"Found ${{ }} in run line of {path.name}:{lineno}: {line}"
                )


def _run_pareto_check(tmp_path, status, gh_exit=0):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    log = tmp_path / "gh.log"
    gh = bin_dir / "gh"
    gh.write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" > {log}\nexit {gh_exit}\n', encoding="utf-8")
    gh.chmod(0o755)
    reason = tmp_path / "reason.txt"
    reason.write_text("HTTP 429\n", encoding="utf-8")
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}
    result = subprocess.run(
        [
            sys.executable,
            str(_ROOT / "scripts" / "pareto_check.py"),
            "--status",
            status,
            "--reason-file",
            str(reason),
            "--repo",
            "o/r",
            "--head-sha",
            "abc123",
        ],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    return result, log.read_text(encoding="utf-8")


def test_pareto_check_conclusions_and_non_fatal_api_failure(tmp_path) -> None:
    for status, verdict in (("0", "success"), ("4", "neutral"), ("1", "failure")):
        result, log = _run_pareto_check(tmp_path, status)
        assert result.returncode == 0
        assert f"conclusion={verdict}" in log
        if status == "4":
            assert "::warning title=Pareto unavailable::HTTP 429" in result.stdout
    failed, _ = _run_pareto_check(tmp_path, "4", gh_exit=1)
    assert failed.returncode == 0
    assert "non-fatal" in failed.stdout
