<!--
SPDX-FileCopyrightText: 2026 Caleb Cushing

SPDX-License-Identifier: CC-BY-NC-SA-4.0
-->

# Downstream Specs Design

## Intent

Consumers need the design decisions behind rendered files. When a Renovate
copier update lands `.rej` conflicts, the update contract tells the resolver
which side wins. Other rendered behavior has the same gap.

`copier.yaml` excludes `docs/`. No spec reaches a consumer. Rendered
`AGENTS.md` points only to the template repo.

## Goals

- Deliver specs whose decisions reach generated files.
- Keep authoring-only specs out of renders.
- Tell template authors when a spec needs a twin.
- Point consumers at local specs and the update contract.

## Non-goals

- Do not ship authoring-only specs.
- Do not rewrite spec bodies for consumers.
- Do not add Copier answers.

## Approaches

1. **Render selected specs as `.md.jinja` twins.** Chosen. Consumers get
   design context alongside the files. Each spec keeps one authoring body.
   Cost: two files per shared spec.
2. **Render one short conflict guide.** Rejected. The guide duplicates
   rules from the update contract and drifts over time.
3. **Link to specs on GitHub.** Rejected. Links go stale against the
   consumer's tag and need network access.

## Decisions

- Each shared spec gets a `.md.jinja` twin beside its authoring `.md`.
- Authoring-only specs stay in `_exclude`:
  - `docs/superpowers/specs/2026-09-07-template-repo-design.md`
  - `docs/superpowers/specs/2026-11-04-pnpm-migration-design.md`
  - `docs/superpowers/specs/2026-11-14-ruff-design.md`
  - `docs/superpowers/specs/2026-12-14-downstream-specs-design.md`
  - `docs/superpowers/specs/2026-12-18-render-lint-design.md`
- Shared spec twins render their SPDX header with `{{ docs_license }}`,
  falling back to `CC-BY-NC-SA-4.0` when an update predates the answer.
  Literal Jinja examples in spec bodies stay literal in the render.
- `AGENTS.md` records the convention: a spec that applies downstream gets
  a `.md.jinja` twin.
- `AGENTS.md.jinja` points consumers at local `docs/superpowers/specs/`
  and names the update contract for `.rej` resolution.
- Render tests assert shared specs exist, authoring-only specs stay out,
  literal Jinja examples survive, and the header follows `docs_license`.

## Verification

- `uv run --group dev pytest tests/ -q` passes.
- `pnpm lint` passes.
