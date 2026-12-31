<!--
SPDX-FileCopyrightText: 2026 Caleb Cushing

SPDX-License-Identifier: CC-BY-NC-SA-4.0
-->

# Mise Wrapper Design

## Intent

Fresh TypeScript clones must run repository checks without a global mise,
asdf, or direnv installation. XTC-208 establishes the pattern in the shared
workflow, delivers it through `base-template`, and validates it in `ghb`.
Later migrations must reuse this pattern instead of inventing local variants.

## Goals

- Add an opt-in reusable mise workflow before changing generated callers.
- Pin mise and development tools with committed repository files.
- Preserve the existing TypeScript checks and their package-manager behavior.
- Seed a usable lockfile without Copier trusted tasks or consumer backports.
- Update `ghb` through a normal Copier update.

## Non-goals

- Migrate every repository or developer tool in this slice.
- Replace `pnpm.yml`, `maven.yml`, or their existing callers.
- Change Maven, Gradle, Java, Corepack, `packageManager`, or uv ownership.
- Replace application dependency locks with `mise.lock`.
- Add CI caching or adopt `jdx/mise-action`.
- Remove asdf or direnv from the maintainer's machine.
- Change Kalyx, jig, or Maven and Gradle Checkstyle integration.
- Claim macOS, Windows, or Linux ARM64 support in this slice.

## Approaches

1. **Phased wrapper adoption.** Chosen. Prove an additive reusable workflow,
   change only the TypeScript template branch, then update `ghb` through
   Copier. Each phase has a runnable acceptance path.
2. **Global mise and `jdx/mise-action`.** Rejected. A global tool breaks the
   fresh-clone contract. The action duplicates the wrapper's install path.
3. **Migrate all repositories together.** Rejected. A broad cutover would mix
   TypeScript, Java, and developer-tool decisions without a canary.

## Decisions

### Repository contract

- Commit an executable `./bin/mise`. Generate it with
  `mise generate install-script --localize --write ./bin/mise`.
- The wrapper pins mise. Upgrade it through explicit regeneration and review.
- `mise.toml` pins wrapper-managed tools. `mise.lock` locks their artifacts.
- Scripts and CI invoke `./bin/mise` explicitly. Bare `mise` and a relative
  `./bin` on `PATH` are not equivalent contracts.
- Keep wrapper binaries, tools, cache, and state under ignored `.mise/`
  directories. Isolate the wrapper from user-global mise configuration.
- TypeScript renders receive the wrapper, tool configuration, and lockfile.
  Java and config task graphs remain unchanged.

### Pins and lock ownership

- Copy the existing Node.js, Python, shfmt, and Shellcheck pins exactly into
  `mise.toml`. Keep pnpm in `packageManager`, not in mise.
- `mise.toml` is authoritative for wrapper-managed tools. `.tool-versions`
  remains available to asdf users. Mise does not lock tools declared only in
  `.tool-versions`.
- Keep `.tool-versions` in `_skip_if_exists`. Copier must not rewrite consumer
  pins during adoption or later updates.
- During adoption, compare `.tool-versions` with `mise.toml`. Stop on a
  mismatch until the consumer owner chooses the intended pin. Never resolve a
  conflict by silently selecting either file.
- Use a manually opened Copier update PR for each consumer's first adoption.
  Keep automerge disabled. Record every compared pin and its resolution in the
  PR body. Copier cannot supply this gate because matching incoming files
  produce no conflict against a skipped `.tool-versions`.
- The current wrapper-managed `ghb` and `base-template` pins match. Its canary
  needs no wrapper-managed version change. `packageManager` follows its existing
  update path.
- Generate the initial `mise.lock` in `base-template` with the pinned wrapper.
  Commit it as template source. Copier delivers it without trusted tasks or
  manual consumer edits.
- Support only Linux x86_64 (`linux-x64`) in this slice. Generate lock entries
  for every locked tool on that platform. Add another platform only with its
  lock entries and locked-install verification.
- Add `mise.lock` to `_skip_if_exists`. Copier seeds it once, then the consumer
  owns its lock updates.
- A later template change to `mise.toml` requires an explicit consumer lock
  refresh through `./bin/mise`. Locked installation must reject a stale lock.

### TypeScript check task

Define `check` as this ordered graph:

1. Run the existing `npm run setup:corepack` script and expose its pnpm shim to
   later steps.
2. Run `pnpm install --frozen-lockfile`.
3. Run `pnpm run check`.

The existing TypeScript `check` script runs ESLint, Prettier, Shellcheck,
TypeScript typechecking, and `vitest run --coverage`. The mise task must call
that script. An empty task or a stub that only reports success is invalid.

Do not add `uv sync` to this path. Keep uv, Python dependency locks, and REUSE
under their existing owners. Do not add Maven or Gradle work to the task.

### Reusable workflow

Add `.github/workflows/mise.yml` to `xenoterracide/github` as an additive
`workflow_call` workflow. Its `task` string input defaults to `check`.

The workflow must:

1. Check out the caller and require an executable `./bin/mise`.
2. Run `./bin/mise install --locked`.
3. Pass `task` through an environment variable and run
   `./bin/mise run "$task"`.

Start without a cache. Document the caller contract in the `github` README.
Validate it with a temporary caller or fixture. Do not copy generated template
files into the `github` authoring checkout. Leave `pnpm.yml`, `maven.yml`, and
their current consumers unchanged.

### Renovate

- Use Renovate's native mise manager. Do not add a custom regex manager.
- Keep exact upstream release versions in `mise.toml`. Native Renovate
  version-update PRs advance those pins and refresh `mise.lock` in safe mode.
- Apply the existing three-day release-age, branch, and green-check automerge
  policy to native mise version updates, including major releases.
- Disable lock-file maintenance for mise only. It cannot advance exact pins.
  Keep every other manager's lock-maintenance behavior unchanged.
- Set `minimum_release_age = "3d"` in `mise.toml` for non-exact and transitive
  resolution. Mise excludes exact pins and versions already in `mise.lock` from
  this filter. Renovate's release-age rule, not this mise setting, gates the
  exact-pin updates in this design.
- Do not enable trusted template tasks or arbitrary lock-update commands.

### Rollout

1. Merge `mise.yml` in `xenoterracide/github` and verify its caller fixture.
2. In `base-template`, add the TypeScript wrapper files, lock contract, and
   `check` task. Point only the staged TypeScript caller at `mise.yml` by its
   full commit SHA. Keep the Java caller on `maven.yml`.
3. Release `base-template`. Manually open the `ghb` Copier update PR with
   automerge disabled. Record every pin comparison and resolution in its body.
   Resolve only consumer-owned pin reconciliation and ordinary template
   conflicts. Never backport handwritten generated behavior from `ghb` into the
   template.
4. Consider more developer tools and repositories only after `ghb` passes its
   local and required CI checks.

### Deferred Java and Checkstyle work

Keep Kalyx's CLI scope and Maven and Gradle destinations unchanged. Kalyx and
jig still own Java builds. Removing Kalyx's generic launcher scope requires a
separate approved design reversal.

Evaluate standalone Checkstyle in a separate migration. Target Checkstyle
14.5.0, run staged files locally, and check full source sets in CI. Spring's
removed `JavadocStyle` check prevents a behavior-identical upgrade. Record its
replacement or removal in that design instead of hiding it in XTC-208.

## Verification

- Render tests assert the TypeScript wrapper, executable mode, tool pins,
  platform lock entries, and `.mise/` ignore rule.
- Update tests start an existing consumer without `mise.lock`. Assert Copier
  seeds the committed template lock without tasks or manual edits. Other
  fixtures assert Copier preserves existing `.tool-versions` and `mise.lock`.
  Copier configuration contains no trusted tasks.
- Rehearse first adoption with a mismatched consumer pin. The manually opened
  PR must keep automerge disabled and wait for an owner-recorded resolution.
- On a clean Linux x86_64 checkout, `command -v mise`, `command -v asdf`, and
  `command -v direnv` fail. No directory activation is available.
- In that checkout, `./bin/mise lock --check`,
  `./bin/mise install --locked`, and `./bin/mise run check` succeed.
- Change one `mise.toml` pin without refreshing the lock in a disposable
  fixture. Assert both `./bin/mise lock --check` and
  `./bin/mise install --locked` fail.
- The `check` output shows the existing ESLint, Prettier, Shellcheck,
  typecheck, and Vitest commands. Assert at least one passing Vitest file and
  one passing test. A no-op task does not pass.
- Run the same locked-install and real-test acceptance in the reusable
  workflow's Linux x86_64 caller.
- Assert the staged TypeScript workflow uses the full `mise.yml` commit SHA.
  Assert the Java workflow and existing reusable-workflow callers stay
  unchanged.
- Run a native-manager Renovate fixture in safe mode with an aged exact-pin
  release. Assert the version update changes both `mise.toml` and `mise.lock`.
  Assert the configuration retains the three-day cooldown and green-check
  automerge for majors, disables mise lock maintenance, and leaves other lock
  maintenance unchanged.
- Update `ghb` exclusively through Copier. Repeat the fresh-clone acceptance
  there and inspect local and CI logs for real Vitest execution.
- Documentation covers first-use bootstrap, wrapper upgrades, exact-release
  and lock updates, supported platforms, and manual pin-conflict resolution.

## Consumer impact

Fresh TypeScript consumers gain a self-contained Linux x86_64 check path.
Existing consumers receive these files only when their template update adopts
this slice. Their `.tool-versions` and seeded lockfile remain consumer-owned.
Application dependency managers and Java builds keep their current behavior.
