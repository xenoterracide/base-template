<!--
SPDX-FileCopyrightText: 2026 Caleb Cushing

SPDX-License-Identifier: CC-BY-NC-SA-4.0
-->

# Heal Lock and Logging Design

## Intent

Heals serialize on one lock per user, and every run leaves its own log.
Cross-worktree races and silent failures become diagnosable.

## Why

- The lock is `$git_dir/heal.lock`. Each worktree has its own git dir. Two
  worktrees heal at once against one `~/.asdf`.
- Every failure is `|| echo "heal: <step> failed" >&2`. Callers that capture
  stderr drop the string. No log remains.
- The script trusts `asdf install`. The nodejs plugin hides a node-build
  update failure, so a stale definition set looks like a bad version.
- `~/.asdf` and `~/.local/bin` are user-global. A repo-local lock cannot
  serialize two checkouts healing the same state.

## Goals

- One lock per user under XDG state.
- One log per run with each step's name, timestamp, and output.
- Pin verification with one plugin-update retry.
- Exit 0 unchanged.

## Non-goals

- No scope changes: heal stays full-scope, callers gate only whether to
  invoke it.
- No caller changes: hooks, `.envrc`, and `contribute` are untouched.
- No fix for `asdf-nodejs` swallowing its update stderr; the run log
  mitigates it.

## Approaches

1. One lock per user under `${XDG_STATE_HOME:-$HOME/.local/state}/heal/`.
2. One lock per repo, outside the git dir.
3. Keep the per-worktree git-dir lock.

Picked 1: `~/.asdf` and `~/.local/bin` are user-global. A repo-local lock
still lets two checkouts race the same state. XDG names no lock location;
`$XDG_RUNTIME_DIR` is unset in ssh, cron, and some hook shells, and state
home always defaults to `~/.local/state`.

## Decisions

- Lock: one per user — `${XDG_STATE_HOME:-$HOME/.local/state}/heal/lock`.
  It supersedes the prior lock, `flock -w 300` on
  `$(git rev-parse --git-dir)/heal.lock`. The wait
  (`flock -w ${HEAL_LOCK_WAIT:-300}`), the timeout skip, and the
  unlocked-when-`flock`-is-missing semantics carry over unchanged.
- Log: one file per run, `heal-<UTC timestamp>.log` beside the lock. The
  header names the repo root. Each step writes its name, a timestamp, and
  its output. Keep the newest 10 logs; prune older at run start. A failed
  step prints the log path to stderr.
- Verify: `asdf current` must resolve every `.tool-versions` pin after
  `asdf install`. On failure, run `asdf plugin update --all`, retry
  `asdf install` once, verify again. A second failure is a failed step.
  A missing asdf warns once and skips.
- Exit 0 stands: a failed heal never breaks checkout, merge, direnv, or
  contribute.

## Verification

- `uv run --group dev pytest tests/ -q` passes.
- `pnpm lint` passes.
- Manual repro per XTC-151's acceptance criteria, pasted into its PR.
