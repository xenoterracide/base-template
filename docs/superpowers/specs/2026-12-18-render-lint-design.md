<!--
SPDX-FileCopyrightText: 2026 Caleb Cushing

SPDX-License-Identifier: CC-BY-NC-SA-4.0
-->

# Render Lint Design

## Intent

A render must pass its own prettier rules as copier emits it. Consumers'
CI checks exactly those bytes; Renovate PRs stall when a seed carries a
defect. The template's own gates never saw them: `tests/verify.sh`
commits the render through the pre-commit hook before running
`pnpm lint:prettier`, so the check inspects bytes the hook already healed.
The verify matrix went green on #406 while the same raw render failed
prettier and stalled ghb#702, github#342, and semver#429.

## Goals

- Both gates check raw render bytes before any hook heals them:
  `tests/verify.sh` and the pytest render suite.
- HEAD renders are prettier-clean: every seed defect the raw check trips
  on is fixed at the source, matching the bytes consumer hooks already
  heal.

## Non-goals

- No `proseWrap` change; preserve mode keeps author line breaks.
- No split-span detection; that class stays on prose review.
- No new CI job; both gates land in existing jobs.

## Approaches

1. **Raw checks in both gates, plus seed fixes.** Chosen. The deep gate
   becomes honest and the fast gate catches the class on every PR and
   locally. Cost: the seed fixes the raw check demands; Decisions records
   what they turned out to be.
2. **Reorder verify.sh only.** Rejected. The three-variant matrix is
   slow feedback; the pytest job already renders once per session.
3. **`proseWrap: always`.** Rejected. It re-flows every markdown file in
   the family and leaves the heal-order blind spot in place.

## Decisions

- `tests/verify.sh` runs `pnpm lint:prettier` right after install, before
  the healing commit. The commit stays: `lint:reuse` needs a committed
  tree, because git 2.56 drops untracked siblings from
  `ls-files --ignored`.
- `tests/test_render.py` gains `test_render_is_prettier_clean` over the
  session `generated` fixture. It runs
  `pnpm exec prettier --ignore-unknown --check <render>` from the
  template root; prettier discovers the render's `.prettierrc.yaml` and
  resolves its declared plugins from the template's install
  (probe-verified 2026-12-18). The template's devDependencies must keep
  covering those plugins; the gate fails loudly if they disappear.
- `eslint.config.cts.jinja` unquotes the `complexity` key: prettier's
  `quoteProps: as-needed` unquotes bare identifiers, and consumer hooks
  already heal this on first commit. Hyphenated rule keys stay quoted.
- `README.md.jinja` keeps the blank line after `## License`: the
  `{%- if license %}` trim ate it; the tag re-trims to `{% if ... -%}`.
- The java seeds carry the same class, found by the gate on its first
  run: a blank line after the XML declaration in five seeds, a
  whitespace-only line in the four checkstyle configs, and five
  over-width elements in the parent pom. All are ported to the healed
  form; the shorter `configLocation` lines stay single-line.
- `test_eslint_carries_the_family_metrics` pins the unquoted form.
- This spec is authoring-only; `_exclude` lists it.

## Verification

- `uv run --group dev pytest tests/ -q`
- `./tests/verify.sh config` and `./tests/verify.sh typescript` locally;
  the CI matrix proves all three variants.
