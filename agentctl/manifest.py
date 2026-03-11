"""Persistent manifest for agentctl-managed worktrees."""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path


@dataclass
class ManifestEntry:
    """A single managed worktree."""

    name: str  # e.g. "auth-fix"
    branch: str  # e.g. "agent/auth-fix"
    path: str  # relative, e.g. "worktrees/auth-fix"
    prefix: str
    base_ref: str
    created_at: str  # ISO 8601


@dataclass
class Manifest:
    """Top-level manifest file."""

    version: int = 1
    workdir: str = "worktrees"
    entries: list[ManifestEntry] = field(default_factory=list)


# ---------------------------------------------------------------------------
# name validation
# ---------------------------------------------------------------------------

_NAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]*$")


def validate_worktree_name(name: str) -> bool:
    """Return True if *name* is a valid worktree name."""
    return bool(_NAME_RE.match(name))


# ---------------------------------------------------------------------------
# paths
# ---------------------------------------------------------------------------

def manifest_path(root: str) -> Path:
    """Return the path to the manifest file."""
    return Path(root) / ".agentctl" / "manifest.json"


def ensure_agentctl_dir(root: str) -> Path:
    """Create .agentctl/ if it doesn't exist. Returns the directory path."""
    d = Path(root) / ".agentctl"
    d.mkdir(parents=True, exist_ok=True)
    return d


# ---------------------------------------------------------------------------
# load / save
# ---------------------------------------------------------------------------

def load_manifest(root: str) -> Manifest | None:
    """Load manifest from disk, or None if missing (graceful degradation)."""
    p = manifest_path(root)
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        entries = [
            ManifestEntry(**e) for e in data.get("entries", [])
        ]
        return Manifest(
            version=data.get("version", 1),
            workdir=data.get("workdir", "worktrees"),
            entries=entries,
        )
    except (json.JSONDecodeError, TypeError, KeyError):
        return None


def save_manifest(root: str, manifest: Manifest) -> None:
    """Atomic write: .tmp + os.replace."""
    ensure_agentctl_dir(root)
    p = manifest_path(root)
    tmp = p.with_suffix(".json.tmp")
    data = {
        "version": manifest.version,
        "workdir": manifest.workdir,
        "entries": [asdict(e) for e in manifest.entries],
    }
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(str(tmp), str(p))


def add_entry(root: str, entry: ManifestEntry) -> None:
    """Add an entry to the manifest (creates manifest if needed)."""
    manifest = load_manifest(root)
    if manifest is None:
        manifest = Manifest()
    manifest.entries.append(entry)
    save_manifest(root, manifest)


def remove_entry(root: str, name: str) -> None:
    """Remove an entry by name. No-op if manifest missing or name not found."""
    manifest = load_manifest(root)
    if manifest is None:
        return
    manifest.entries = [e for e in manifest.entries if e.name != name]
    save_manifest(root, manifest)


# ---------------------------------------------------------------------------
# .gitignore helper
# ---------------------------------------------------------------------------

def ensure_gitignore_entries(root: str, entries: list[str]) -> None:
    """Append entries to .gitignore if not already present (idempotent)."""
    gitignore = Path(root) / ".gitignore"
    existing = ""
    if gitignore.exists():
        existing = gitignore.read_text(encoding="utf-8")

    existing_lines = set(existing.splitlines())
    to_add = [e for e in entries if e not in existing_lines]
    if not to_add:
        return

    # Ensure trailing newline before appending
    if existing and not existing.endswith("\n"):
        existing += "\n"

    with gitignore.open("a", encoding="utf-8") as f:
        if not existing:
            f.write("# agentctl\n")
        else:
            f.write("\n# agentctl\n")
        for entry in to_add:
            f.write(f"{entry}\n")


def now_iso() -> str:
    """Return current UTC time as ISO 8601 string."""
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# agent context template
# ---------------------------------------------------------------------------

_DEFAULT_TEMPLATE = """\
# Agent Context

## Worktree
- **Name:** {{name}}
- **Branch:** {{branch}}
- **Base:** {{base_ref}}
- **Created:** {{created_at}}

## Task
<!-- Describe what this agent should work on -->


## Rules
- Work only within this worktree
- Commit frequently with clear messages
- Push when ready: `git push -u origin {{branch}}`
- Do not modify files outside this worktree
- Run `agentctl sync` before starting if the branch is behind
"""


def custom_template_path(root: str) -> Path:
    """Return path to user's custom template at .agentctl/template.md."""
    return Path(root) / ".agentctl" / "template.md"


def load_template(root: str) -> str:
    """Load custom template if it exists, otherwise return default."""
    p = custom_template_path(root)
    if p.exists():
        return p.read_text(encoding="utf-8")
    return _DEFAULT_TEMPLATE


def render_template(template: str, entry: ManifestEntry) -> str:
    """Replace {{placeholders}} in the template with entry values."""
    replacements = {
        "{{name}}": entry.name,
        "{{branch}}": entry.branch,
        "{{base_ref}}": entry.base_ref,
        "{{created_at}}": entry.created_at,
        "{{prefix}}": entry.prefix,
        "{{path}}": entry.path,
    }
    result = template
    for key, value in replacements.items():
        result = result.replace(key, value)
    return result


def write_agent_context(root: str, entry: ManifestEntry) -> None:
    """Write a CLAUDE.md into the worktree directory."""
    template = load_template(root)
    content = render_template(template, entry)
    target = Path(root) / entry.path / "CLAUDE.md"
    target.write_text(content, encoding="utf-8")
