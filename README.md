# agentctl

Git worktree manager for parallel agentic workflows. Spin up isolated worktrees so multiple AI agents (or humans) can work in the same repo without conflicts.

## Install

```bash
uv tool install .
```

## Commands

| Command | Description |
|---------|-------------|
| `agentctl init` | Create multiple worktrees at once |
| `agentctl add <name>` | Add a single worktree |
| `agentctl list` | Show all worktrees with status |
| `agentctl rm <name>` | Remove a worktree (with safety checks) |
| `agentctl sync` | Rebase/merge current branch on its base |
| `agentctl reset --yes` | Tear down all worktrees and branches |
| `agentctl clean` | Prune stale worktree references |
| `agentctl pr comments` | Fetch GitHub PR comments (requires `gh`) |
| `agentctl doctor` | Check git/gh setup |

## Quick start

```bash
agentctl init -n 3 --names "auth,api,billing"   # create 3 named worktrees
agentctl list                                     # check status
agentctl add docs                                 # add one more later
agentctl sync --all                               # keep all branches up to date
agentctl rm auth                                  # clean up when done
```

## Agent mode

Set `AGENTCTL_MODE=agent` to restrict the CLI to safe operations. Topology-changing commands (`init`, `add`, `rm`, `clean`, `reset`) are denied; read/sync commands (`list`, `sync`, `pr comments`, `doctor`) are allowed.

## License

MIT
