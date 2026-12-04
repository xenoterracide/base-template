<!--
SPDX-FileCopyrightText: 2026 Caleb Cushing

SPDX-License-Identifier: CC-BY-NC-SA-4.0
-->

# SPDX copyright prefix

Authoring date: 2026-12-03.

## Decision

SPDX headers drop the `Copyright ©` prefix. A header reads:

    # SPDX-FileCopyrightText: 2026 Caleb Cushing

`--copyright-prefix spdx` writes that form.

## Why

The word already appears in the tag. The symbol forced one exception:
`.properties` files skipped it because JetBrains reads them as non-UTF-8.
Dropping both gives every file class one prefix.

## Mechanism

- `.lintstagedrc.cjs` and its `.jinja` source pass `--copyright-prefix spdx`.
  The `symbol` constant becomes `prefix`.
- The sweep rewrites existing headers and `REUSE.toml` annotation strings.
- Renovate's end-year managers match `SPDX-FileCopyrightText: <year>` and the
  TOML form `SPDX-FileCopyrightText = "<year>`, so both keep bumping.
- `reuse annotate` replaces the old line in place and keeps the year range.
  Tested: `2023-2026` stayed.

## Non-goals

- README's prose notice keeps its wording.
- Consumers convert per file on their next commit. A full sweep needs a run in
  each repo.
