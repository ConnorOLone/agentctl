"""Low-level git helpers. Every function takes an explicit *cwd* so callers
never have to ``os.chdir``."""

from __future__ import annotations

import subprocess
import sys

from agentctl.model import Worktree


# ---------------------------------------------------------------------------
# runner
# ---------------------------------------------------------------------------

def run_git(
    *args: str,
    cwd: str | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    """Run a git command and return the completed process."""
    try:
        return subprocess.run(
            ["git", *args],
            capture_output=True,
            text=True,
            check=check,
            cwd=cwd,
        )
    except FileNotFoundError:
        print("Error: git is not installed or not on PATH.", file=sys.stderr)
        raise SystemExit(1)
    except subprocess.CalledProcessError as e:
        stderr = e.stderr.strip()
        if stderr:
            print(f"git error: {stderr}", file=sys.stderr)
        raise


# ---------------------------------------------------------------------------
# repo discovery
# ---------------------------------------------------------------------------

def get_repo_root() -> str:
    """Return the repo root for the current working directory."""
    result = run_git("rev-parse", "--show-toplevel", check=False)
    if result.returncode != 0:
        print("Error: not inside a git repository.", file=sys.stderr)
        raise SystemExit(1)
    return result.stdout.strip()


# ---------------------------------------------------------------------------
# worktree operations
# ---------------------------------------------------------------------------

def worktree_prune(cwd: str) -> None:
    run_git("worktree", "prune", cwd=cwd)


def worktree_add(path: str, branch: str, base: str, cwd: str) -> None:
    run_git("worktree", "add", "-b", branch, path, base, cwd=cwd)


def worktree_remove(path: str, cwd: str, force: bool = False) -> None:
    args = ["worktree", "remove"]
    if force:
        args.append("--force")
    args.append(path)
    run_git(*args, cwd=cwd)


def worktree_is_dirty(path: str) -> tuple[bool, str]:
    """Check if a worktree has uncommitted changes.

    Returns (is_dirty, status_output).
    """
    result = run_git("status", "--porcelain", cwd=path, check=False)
    output = result.stdout.strip()
    return bool(output), output


def worktree_list_human(cwd: str) -> str:
    """Return the human-readable ``git worktree list`` output."""
    return run_git("worktree", "list", cwd=cwd).stdout.strip()


def worktree_list_porcelain(cwd: str) -> list[Worktree]:
    """Parse ``git worktree list --porcelain`` into structured data."""
    result = run_git("worktree", "list", "--porcelain", cwd=cwd)
    worktrees: list[Worktree] = []
    current: dict[str, str | bool] = {}

    for line in result.stdout.splitlines():
        if line.startswith("worktree "):
            if current:
                worktrees.append(_dict_to_worktree(current))
            current = {"path": line.split(" ", 1)[1]}
        elif line.startswith("HEAD "):
            current["head"] = line.split(" ", 1)[1]
        elif line.startswith("branch "):
            # refs/heads/agent/task-1 -> agent/task-1
            current["branch"] = line.split(" ", 1)[1].removeprefix("refs/heads/")
        elif line == "bare":
            current["bare"] = True

    if current:
        worktrees.append(_dict_to_worktree(current))

    return worktrees


def _dict_to_worktree(d: dict) -> Worktree:
    return Worktree(
        path=str(d.get("path", "")),
        branch=d.get("branch"),  # type: ignore[arg-type]
        head=d.get("head"),  # type: ignore[arg-type]
        bare=bool(d.get("bare", False)),
    )


# ---------------------------------------------------------------------------
# fetch / branch helpers
# ---------------------------------------------------------------------------

def fetch_origin(cwd: str) -> None:
    run_git("fetch", "origin", "--prune", cwd=cwd)


def resolve_base_ref(cwd: str, base: str | None = None) -> str:
    """Determine the base ref for new worktrees.

    Priority: explicit ``--base`` > ``origin/HEAD`` > ``origin/main`` > ``origin/master`` > ``main``.
    """
    if base:
        return base

    # Try origin/HEAD
    result = run_git(
        "symbolic-ref", "-q", "refs/remotes/origin/HEAD",
        cwd=cwd, check=False,
    )
    if result.returncode == 0 and result.stdout.strip():
        return result.stdout.strip().removeprefix("refs/remotes/")

    # Try origin/main
    result = run_git("rev-parse", "--verify", "origin/main", cwd=cwd, check=False)
    if result.returncode == 0:
        return "origin/main"

    # Try origin/master
    result = run_git("rev-parse", "--verify", "origin/master", cwd=cwd, check=False)
    if result.returncode == 0:
        return "origin/master"

    # Fallback to local main
    return "main"


def branch_exists(branch: str, cwd: str) -> bool:
    result = run_git(
        "show-ref", "--verify", "--quiet", f"refs/heads/{branch}",
        cwd=cwd, check=False,
    )
    return result.returncode == 0


def get_current_branch(cwd: str) -> str | None:
    """Get the current branch name, or None if in detached HEAD."""
    result = run_git("symbolic-ref", "--short", "-q", "HEAD", cwd=cwd, check=False)
    if result.returncode != 0:
        return None
    return result.stdout.strip()


def sync_branch(
    base: str,
    strategy: str = "rebase",
    autostash: bool = False,
    cwd: str | None = None,
) -> tuple[bool, str, bool]:
    """Sync current branch with base using rebase or merge.

    Returns:
        (success, message, had_conflicts)
    """
    if strategy == "rebase":
        args = ["rebase"]
        if autostash:
            args.append("--autostash")
        args.append(base)
        result = run_git(*args, cwd=cwd, check=False)
        success = result.returncode == 0
        conflicts = "CONFLICT" in result.stdout or "conflict" in result.stderr.lower()
        return success, result.stderr.strip() or result.stdout.strip(), conflicts

    elif strategy == "merge":
        result = run_git("merge", "--no-edit", base, cwd=cwd, check=False)
        success = result.returncode == 0
        conflicts = "CONFLICT" in result.stdout or "conflict" in result.stderr.lower()
        return success, result.stderr.strip() or result.stdout.strip(), conflicts

    else:
        raise ValueError(f"Unknown strategy: {strategy}")


# ---------------------------------------------------------------------------
# branch management
# ---------------------------------------------------------------------------

def list_branches(pattern: str, cwd: str) -> list[str]:
    """List local branches matching the given pattern.

    Pattern should be a git branch --list pattern (e.g., 'agent/*').
    """
    result = run_git("branch", "--list", pattern, cwd=cwd, check=False)
    if result.returncode != 0:
        return []

    branches = []
    for line in result.stdout.splitlines():
        # Strip leading '* ' or '  ' and whitespace
        branch = line.strip().lstrip("* ").strip()
        if branch:
            branches.append(branch)
    return branches


def delete_local_branch(branch: str, cwd: str, force: bool = True) -> bool:
    """Delete a local branch.

    Returns True if successful, False otherwise.
    """
    flag = "-D" if force else "-d"
    result = run_git("branch", flag, branch, cwd=cwd, check=False)
    return result.returncode == 0


def delete_remote_branch(branch: str, remote: str, cwd: str) -> bool:
    """Delete a branch on the remote.

    Returns True if successful, False otherwise.
    """
    result = run_git("push", remote, "--delete", branch, cwd=cwd, check=False)
    return result.returncode == 0


def get_ahead_behind(branch: str, base: str, cwd: str) -> tuple[int, int]:
    """Return (ahead, behind) counts for *branch* relative to *base*."""
    result = run_git(
        "rev-list", "--left-right", "--count", f"{base}...{branch}",
        cwd=cwd, check=False,
    )
    if result.returncode != 0:
        return 0, 0
    parts = result.stdout.strip().split()
    if len(parts) == 2:
        try:
            # left-right: left = behind (base ahead), right = ahead (branch ahead)
            return int(parts[1]), int(parts[0])
        except ValueError:
            return 0, 0
    return 0, 0
