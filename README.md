# agentctl

Git worktree bootstrapper for agentic workflows. Sets up isolated worktrees so
multiple AI agents (or humans) can work in the same repo without stepping on
each other.

## Install

```bash
# recommended — isolated install, available globally
uv tool install .

# or editable dev install
uv pip install -e .
```

After install, `agentctl` is available on your PATH.

## Usage

Run from anywhere inside a git repository. All commands automatically normalize to the repo root, so they work correctly from any subdirectory.

### Initialize worktrees

```bash
agentctl init                          # 2 worktrees, default settings
agentctl init --count 4                # 4 worktrees
agentctl init -n 3 --prefix ai        # branches: ai/task-1 .. ai/task-3
agentctl init --base origin/develop    # branch off develop instead of main

# Named worktrees
agentctl init -n 2 --names "auth-fix,api-refactor"
agentctl init -n 3                     # interactive prompts for names (TTY)
agentctl init -n 3 --no-interactive    # use task-1, task-2, task-3
```

Creates `worktrees/<name>` under the repo root, each on a new branch
`<prefix>/<name>` based on the resolved base ref. Persists state in
`.agentctl/manifest.json` and ensures `.gitignore` covers `worktrees/` and
`.agentctl/`.

### Add a single worktree

```bash
agentctl add billing-api               # creates worktrees/billing-api
agentctl add billing-api --base dev    # branch off dev
```

Reads prefix and workdir from the manifest if it exists (so you don't need to
re-specify `--prefix` or `--workdir`).

### List worktrees

```bash
agentctl list          # rich table with status, ahead/behind
agentctl list --json   # structured JSON with dirty/ahead/behind fields
```

The table shows name, branch, dirty/clean status, ahead/behind counts, and path.

### Clean stale references

```bash
agentctl clean
```

### Remove a worktree

```bash
agentctl rm auth-fix                    # by name
agentctl rm worktrees/auth-fix          # explicit path
agentctl rm                             # interactive selection (TTY)
agentctl rm auth-fix --force            # remove despite uncommitted changes
agentctl rm auth-fix --delete-remote    # also delete remote branch
```

**Safety:** `rm` checks for uncommitted changes and refuses to remove dirty
worktrees unless `--force` is passed. It also cleans up the local branch (and
optionally the remote branch) and removes the entry from the manifest.

### Reset worktrees and branches

Completely reset the agent workspace: remove all worktrees, delete branches, and optionally recreate fresh worktrees.

```bash
agentctl reset --yes                           # remove worktrees & delete local branches
agentctl reset --yes --delete-remote           # also delete remote branches
agentctl reset --yes --recreate                # reset and recreate 2 worktrees
agentctl reset --yes --recreate -n 4           # reset and recreate 4 worktrees
agentctl reset --yes --prefix ai               # reset branches with 'ai' prefix
agentctl reset --yes --recreate --base develop # recreate from develop branch
agentctl reset --yes --recreate --names "a,b"  # recreate with specific names
```

**Behavior:**
- Requires `--yes` flag to prevent accidental resets
- Removes all worktrees under `--workdir` (default: `worktrees`)
- Prunes worktree references
- Deletes all local branches from manifest (falls back to glob pattern `<prefix>/*`)
- Optionally deletes matching remote branches with `--delete-remote`
- Clears and optionally rebuilds the manifest
- Optionally recreates worktrees with `--recreate` (supports `--names`)

**User-only command** — denied in agent mode.

### Sync branch with base

Keep long-running agent branches up-to-date after other branches merge into main.

```bash
agentctl sync                              # rebase on auto-detected base
agentctl sync --strategy merge             # use merge instead of rebase
agentctl sync --base origin/develop        # explicit base ref
agentctl sync --autostash                  # auto-stash local changes
agentctl sync --json                       # structured output
agentctl sync --all                        # sync ALL managed worktrees

# Agent usage
AGENTCTL_MODE=agent agentctl sync          # allowed in agent mode
```

**`--all` mode:** Syncs every managed worktree (from manifest or auto-discovered).
Prints a summary of results.

### View PR comments

Fetch all PR comments (issue + review comments) without manual copy/paste.

```bash
agentctl pr comments                    # auto-detect PR from current branch
agentctl pr comments --pr 123           # explicit PR number
agentctl pr comments --json             # structured output
agentctl pr comments --full             # full comment bodies (no truncation)
```

**Requirements:**
- `gh` CLI must be installed and authenticated
- Run `gh auth login` if not authenticated

**Output includes:**
- Author, timestamp, comment body
- File path and line (for review comments)
- Comment URL

### Check system dependencies

```bash
agentctl doctor
```

Validates:
- git installation and repo root
- gh CLI installation and authentication
- Helpful for debugging setup issues

### Version

```bash
agentctl --version
```

## Manifest

agentctl stores persistent state in `.agentctl/manifest.json`. This tracks:
- Worktree names, branches, paths, and creation times
- Branch prefix and base ref

The manifest is created on first `init` or `add` and is used by `rm`, `reset`,
`list`, and `sync --all` for reliable worktree discovery. If the manifest is
missing (e.g., pre-v0.2 repos), all commands gracefully fall back to git-based
discovery.

## Example workflow

```bash
# User: Set up named agent worktrees
agentctl init -n 3 --names "auth-fix,api-refactor,billing"

# User: Add another worktree later
agentctl add docs-update

# User: Check status
agentctl list

# Agent (in worktree): Stay synced with main
export AGENTCTL_MODE=agent
agentctl sync

# Agent: Check PR feedback
agentctl pr comments --full

# User: Remove a worktree safely
agentctl rm auth-fix

# User: Sync all worktrees at once
agentctl sync --all

# Agent: Verify setup
agentctl doctor
```

## Agent mode

Set `AGENTCTL_MODE=agent` to restrict the CLI to safe commands. Topology-changing
commands (`init`, `add`, `rm`, `clean`, `reset`) are denied, but read-only and safe mutation
commands are allowed.

**Allowed in agent mode:**
- `list` — read worktrees
- `sync` — safe mutation (keeps branches up-to-date)
- `pr comments` — read PR feedback
- `doctor` — diagnostics

**Denied in agent mode:**
- `init` — creates worktrees (topology change)
- `add` — creates a worktree (topology change)
- `rm` — removes worktrees (topology change)
- `clean` — prunes references (topology change)
- `reset` — removes worktrees and deletes branches (topology change)

```bash
export AGENTCTL_MODE=agent
agentctl list               # allowed
agentctl sync               # allowed (safe mutation)
agentctl pr comments        # allowed (read-only)
agentctl init               # denied: 'init' is user-only
```

## Test plan

Manual smoke tests — run from a git repo with a remote called `origin`.

| # | Test | Command | Expected |
|---|------|---------|----------|
| 1 | Init with names | `agentctl init -n 2 --names "auth-fix,api-work"` | Creates `worktrees/auth-fix`, `worktrees/api-work` |
| 2 | Manifest created | `cat .agentctl/manifest.json` | JSON with 2 entries |
| 3 | Init default | `agentctl init --no-interactive` | Creates `worktrees/task-1`, `worktrees/task-2` |
| 4 | Init custom count | `agentctl init -n 3 --prefix ai --no-interactive` | Creates 3 worktrees with `ai/task-*` branches |
| 5 | Init skip existing | Run init twice | Second run skips already-created worktrees |
| 6 | Init branch collision | Create branch `agent/task-1` manually, then init | Error about existing branch |
| 7 | Add single | `agentctl add billing-api` | Creates worktree, updates manifest |
| 8 | Add duplicate | `agentctl add billing-api` (again) | Error: already exists |
| 9 | List rich table | `agentctl list` | Table with Name, Branch, Status, Ahead/Behind, Path |
| 10 | List JSON | `agentctl list --json` | Valid JSON with dirty/ahead/behind fields |
| 11 | Clean | `agentctl clean` | Prunes and shows list |
| 12 | Remove safe | `agentctl rm auth-fix` (clean worktree) | Removes worktree + branch |
| 13 | Remove dirty | Dirty worktree, `agentctl rm auth-fix` | Error: uncommitted changes |
| 14 | Remove force | `agentctl rm auth-fix --force` | Succeeds despite dirty |
| 15 | Remove branch cleanup | `git branch --list "agent/*"` after rm | Branch gone |
| 16 | Remove interactive | `agentctl rm` (no args, TTY) | Arrow-key / numbered selection |
| 17 | Remove missing | `agentctl rm nonexistent` | Clean error message |
| 18 | Agent mode deny | `AGENTCTL_MODE=agent agentctl init` | "Denied: 'init' is user-only" |
| 19 | Agent mode allow | `AGENTCTL_MODE=agent agentctl list` | Works normally |
| 20 | Outside git repo | `cd /tmp && agentctl list` | "not inside a git repository" |
| 21 | Version | `agentctl --version` | Prints `agentctl 0.2.0` |
| 22 | Sync rebase | `agentctl sync` | Fetches and rebases on base |
| 23 | Sync merge | `agentctl sync --strategy merge` | Fetches and merges base |
| 24 | Sync JSON | `agentctl sync --json` | Valid JSON with success/conflicts |
| 25 | Sync all | `agentctl sync --all` | Syncs all managed worktrees, summary |
| 26 | Sync agent mode | `AGENTCTL_MODE=agent agentctl sync` | Works (allowed) |
| 27 | Sync detached HEAD | Checkout detached HEAD, run `agentctl sync` | Error: detached HEAD |
| 28 | PR comments auto | In branch with PR, `agentctl pr comments` | Shows comments |
| 29 | PR comments explicit | `agentctl pr comments --pr 123` | Shows comments for PR #123 |
| 30 | PR comments full | `agentctl pr comments --full --pr 1` | Untruncated comment bodies |
| 31 | PR comments JSON | `agentctl pr comments --json` | Valid JSON array |
| 32 | PR comments no gh | Rename gh binary, `agentctl pr comments` | Error: gh not installed |
| 33 | PR comments no auth | `gh auth logout`, `agentctl pr comments` | Error: not authenticated |
| 34 | Doctor check | `agentctl doctor` | Shows git ✓, gh status, repo root |
| 35 | Subdirectory execution | `cd worktrees/task-1 && agentctl list` | Works (normalizes to repo root) |
| 36 | Reset requires --yes | `agentctl reset` | Error: --yes flag is required |
| 37 | Reset basic | `agentctl init && agentctl reset --yes` | Removes worktrees, deletes local branches |
| 38 | Reset with remote delete | `agentctl reset --yes --delete-remote` | Also deletes branches on origin |
| 39 | Reset and recreate | `agentctl reset --yes --recreate` | Resets then creates 2 fresh worktrees |
| 40 | Reset recreate names | `agentctl reset --yes --recreate --names "a,b"` | Resets then creates named worktrees |
| 41 | Reset agent mode deny | `AGENTCTL_MODE=agent agentctl reset --yes` | "Denied: 'reset' is user-only" |
| 42 | Gitignore entries | `grep "worktrees/" .gitignore && grep ".agentctl/" .gitignore` | Both present |
| 43 | Backward compat | `rm -rf .agentctl && agentctl list` | Still works via git discovery |

## License

MIT
