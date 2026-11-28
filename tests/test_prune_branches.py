"""Tests for scripts/prune-branches.sh using local Git repositories."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "prune-branches.sh"


def _git(repo: Path, *args: str, env: dict[str, str] | None = None) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        env={**os.environ, **(env or {})},
    ).stdout.strip()


def _commit(repo: Path, name: str, env: dict[str, str] | None = None) -> None:
    (repo / name).write_text(name, encoding="utf-8")
    _git(repo, "add", name)
    _git(repo, "commit", "-m", name, env=env)


def _prune(
    repo: Path, *args: str, env: dict[str, str | None] | None = None
) -> subprocess.CompletedProcess[str]:
    # Existing tests expect upstream-less merged branches to be pruned immediately.
    run_env = {**os.environ, "PRUNE_BRANCH_GRACE_SECONDS": "0"}
    for key, value in (env or {}).items():
        if value is None:
            run_env.pop(key, None)
        else:
            run_env[key] = value
    return subprocess.run(
        ["bash", str(_SCRIPT), *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
        env=run_env,
    )


def _refs(repo: Path) -> set[str]:
    return set(_git(repo, "for-each-ref", "--format=%(refname)").splitlines())


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "--bare", "--initial-branch=main", str(origin))
    seed = tmp_path / "seed"
    _git(tmp_path, "init", "--initial-branch=main", str(seed))
    _git(seed, "config", "user.name", "Test")
    _git(seed, "config", "user.email", "test@example.com")
    _commit(seed, "initial")
    _git(seed, "remote", "add", "origin", str(origin))
    _git(seed, "push", "-u", "origin", "main")
    clone = tmp_path / "clone"
    _git(tmp_path, "clone", str(origin), str(clone))
    _git(clone, "config", "user.name", "Test")
    _git(clone, "config", "user.email", "test@example.com")
    return clone


def test_prunes_merged_and_gone_branches(repo: Path) -> None:
    _git(repo, "checkout", "-b", "merged")
    _commit(repo, "merged")
    merged_sha = _git(repo, "rev-parse", "--short", "merged")
    _git(repo, "checkout", "main")
    _git(repo, "merge", "--ff-only", "merged")
    _git(repo, "push", "origin", "main")

    _git(repo, "checkout", "-b", "gone")
    _commit(repo, "gone")
    _git(repo, "push", "-u", "origin", "gone")
    _git(repo, "checkout", "main")
    _git(repo, "merge", "--ff-only", "gone")
    _git(repo, "push", "origin", "main")
    gone_sha = _git(repo, "rev-parse", "--short", "gone")
    _git(repo, "push", "origin", "--delete", "gone")

    result = _prune(repo)

    assert result.returncode == 0, result.stderr
    assert "refs/heads/merged" not in _refs(repo)
    assert "refs/heads/gone" not in _refs(repo)
    assert f"pruned branch merged (was {merged_sha})" in result.stdout
    assert f"pruned branch gone (was {gone_sha})" in result.stdout


def test_keeps_fresh_unpushed_merged_branch(repo: Path) -> None:
    _git(repo, "branch", "fresh")

    preview = _prune(repo, "--dry-run", env={"PRUNE_BRANCH_GRACE_SECONDS": None})
    result = _prune(repo, env={"PRUNE_BRANCH_GRACE_SECONDS": None})

    assert preview.returncode == 0, preview.stderr
    assert preview.stdout == ""
    assert result.returncode == 0, result.stderr
    assert "refs/heads/fresh" in _refs(repo)
    assert result.stdout == ""


def test_prunes_fresh_unpushed_branch_with_zero_grace(repo: Path) -> None:
    _git(repo, "branch", "fresh")

    result = _prune(repo, env={"PRUNE_BRANCH_GRACE_SECONDS": "0"})

    assert result.returncode == 0, result.stderr
    assert "refs/heads/fresh" not in _refs(repo)
    assert "pruned branch fresh" in result.stdout


def test_prunes_pushed_merged_branch_despite_default_grace(repo: Path) -> None:
    _git(repo, "checkout", "-b", "pushed")
    _commit(repo, "pushed")
    _git(repo, "push", "-u", "origin", "pushed")
    _git(repo, "checkout", "main")
    _git(repo, "merge", "--ff-only", "pushed")
    _git(repo, "push", "origin", "main")

    preview = _prune(repo, "--dry-run", env={"PRUNE_BRANCH_GRACE_SECONDS": None})
    result = _prune(repo, env={"PRUNE_BRANCH_GRACE_SECONDS": None})

    assert preview.returncode == 0, preview.stderr
    assert "would prune branch pushed" in preview.stdout
    assert result.returncode == 0, result.stderr
    assert "refs/heads/pushed" not in _refs(repo)
    assert "pruned branch pushed" in result.stdout


def test_prunes_old_unpushed_branch_with_default_grace(repo: Path) -> None:
    backdated = {
        "GIT_AUTHOR_DATE": "@1234567890 +0000",
        "GIT_COMMITTER_DATE": "@1234567890 +0000",
    }
    _git(repo, "checkout", "-b", "old")
    _commit(repo, "old", env=backdated)
    assert _git(repo, "reflog", "show", "--format=%ct", "-1", "refs/heads/old") == "1234567890"
    _git(repo, "checkout", "main")
    _git(repo, "merge", "--ff-only", "old")
    _git(repo, "push", "origin", "main")

    result = _prune(repo, env={"PRUNE_BRANCH_GRACE_SECONDS": None})

    assert result.returncode == 0, result.stderr
    assert "refs/heads/old" not in _refs(repo)
    assert "pruned branch old" in result.stdout


def test_preserves_gone_unmerged_branch(repo: Path) -> None:
    _git(repo, "checkout", "-b", "gone")
    _commit(repo, "gone")
    _git(repo, "push", "-u", "origin", "gone")
    _git(repo, "checkout", "main")
    _git(repo, "push", "origin", "--delete", "gone")

    result = _prune(repo)

    assert result.returncode == 0, result.stderr
    assert "refs/heads/gone" in _refs(repo)
    assert result.stdout == ""


def test_preserves_local_only_and_checked_out_branches(repo: Path) -> None:
    _git(repo, "checkout", "-b", "local-only")
    _commit(repo, "local-only")
    _git(repo, "checkout", "main")
    _git(repo, "checkout", "-b", "checked-out")
    _git(repo, "checkout", "main")
    _git(repo, "worktree", "add", str(repo.parent / "other"), "checked-out")

    preview = _prune(repo, "--dry-run")
    result = _prune(repo)

    assert preview.returncode == 0, preview.stderr
    assert "checked-out" not in preview.stdout
    assert result.returncode == 0, result.stderr
    assert {"refs/heads/local-only", "refs/heads/checked-out"} <= _refs(repo)
    assert result.stdout == ""


def test_prunes_branch_after_worktree_directory_disappears(repo: Path) -> None:
    _git(repo, "branch", "stale")
    worktree = repo.parent / "stale-worktree"
    _git(repo, "worktree", "add", str(worktree), "stale")
    shutil.rmtree(worktree)

    result = _prune(repo)

    assert result.returncode == 0, result.stderr
    assert "refs/heads/stale" not in _refs(repo)


def test_prunes_only_stray_remote_refs(repo: Path) -> None:
    head = _git(repo, "rev-parse", "HEAD")
    _git(repo, "update-ref", "refs/remotes/review/x", head)
    _git(repo, "push", "origin", "HEAD:refs/heads/keep")
    _git(repo, "update-ref", "refs/paseo/workspace", head)

    result = _prune(repo)
    refs = _refs(repo)

    assert result.returncode == 0, result.stderr
    assert "refs/remotes/review/x" not in refs
    assert {"refs/remotes/origin/keep", "refs/remotes/origin/main"} <= refs
    assert "refs/paseo/workspace" in refs
    assert "pruned ref refs/remotes/review/x" in result.stdout


def test_fast_forwards_local_main(repo: Path) -> None:
    _commit(repo, "ahead")
    _git(repo, "push", "origin", "main")
    _git(repo, "reset", "--hard", "HEAD~1")
    _git(repo, "checkout", "--detach", "--quiet")
    before = _git(repo, "rev-parse", "main")

    result = _prune(repo)

    assert result.returncode == 0, result.stderr
    assert _git(repo, "rev-parse", "main") == _git(repo, "rev-parse", "origin/main")
    assert _git(repo, "rev-parse", "main") != before


def test_fast_forwards_checked_out_main_from_another_worktree(repo: Path) -> None:
    _commit(repo, "ahead")
    _git(repo, "push", "origin", "main")
    _git(repo, "reset", "--hard", "HEAD~1")
    before = _git(repo, "rev-parse", "main")
    runner = repo.parent / "runner"
    _git(repo, "worktree", "add", "--detach", str(runner), "HEAD")

    result = _prune(runner)

    assert result.returncode == 0, result.stderr
    assert _git(repo, "rev-parse", "main") == _git(repo, "rev-parse", "origin/main")
    assert _git(repo, "rev-parse", "main") != before


def test_preserves_conflicting_change_in_checked_out_main(repo: Path) -> None:
    upstream = repo.parent / "upstream"
    _git(repo.parent, "clone", str(repo.parent / "origin.git"), str(upstream))
    _git(upstream, "config", "user.name", "Test")
    _git(upstream, "config", "user.email", "test@example.com")
    (upstream / "initial").write_text("origin change", encoding="utf-8")
    _git(upstream, "add", "initial")
    _git(upstream, "commit", "-m", "origin change")
    _git(upstream, "push", "origin", "main")
    before = _git(repo, "rev-parse", "main")
    (repo / "initial").write_text("local change", encoding="utf-8")

    result = _prune(repo)

    assert result.returncode == 0, result.stderr
    assert _git(repo, "rev-parse", "main") == before
    assert (repo / "initial").read_text(encoding="utf-8") == "local change"
    assert result.stdout == ""
    assert result.stderr == ""


def test_dry_run_changes_nothing(repo: Path) -> None:
    _git(repo, "branch", "merged")
    head = _git(repo, "rev-parse", "HEAD")
    _git(repo, "update-ref", "refs/remotes/review/x", head)
    before = _refs(repo)

    result = _prune(repo, "--dry-run")

    assert result.returncode == 0, result.stderr
    assert _refs(repo) == before
    assert "would prune branch merged" in result.stdout
    assert "would prune ref refs/remotes/review/x" in result.stdout


def test_second_run_is_a_quiet_noop(repo: Path) -> None:
    _git(repo, "branch", "merged")
    first = _prune(repo)
    assert first.returncode == 0, first.stderr

    second = _prune(repo)

    assert second.returncode == 0, second.stderr
    assert second.stdout == ""
    assert second.stderr == ""


def test_paseo_hooks_run_branch_prune() -> None:
    config = json.loads((_SCRIPT.parents[1] / "paseo.json").read_text(encoding="utf-8"))
    assert "prune-branches.sh" in config["worktree"]["setup"]
    assert config["worktree"]["teardown"] == "bash scripts/prune-branches.sh || true"
