# Repository Architecture & Multi-Module Rules

Global guidelines for the **00-drone-research-2026** workspace. Sub-modules (`firmware/FC_v01/`) maintain their own dedicated `.agents/` rules, skills, and project tracking; `analyzers/` is governed by `analyzers/AGENTS.md` — the single source of truth for numbering rules, layout, tool table, and verification — plus its numbered `INDEX.md` ledger.

## 1. Documentation & Hardware References
- System architecture specifications: `system_architecture/System Architecture v01.pdf`.
- Research papers: `research_docs/`.
- Hardware component datasheets: `datasheets/`.
- Architectural decisions & notes: `firmware/FC_v01/documents/notes/`.

## 2. Sensor Processing & Analysis Scripts (`/analyzers`)
- Reusable parsers live in `analyzers/lib/` (single blackbox parser, trace parser, SystemView CSV, ellipsoid fit); reusable CLIs in `analyzers/tools/`.
- Single-use probes and outputs are numbered `NNNN` from 0000 in `analyzers/probes/` and `analyzers/artifacts/`; measurement data is `PREFIX_NNNN` in `analyzers/data/`. Every new item is recorded in `analyzers/INDEX.md`.

## 3. Security
- Never commit OAuth secrets, tokens, or `credentials.json` files to Git. All secrets must remain in `.agents/credentials.json` (ignored by `.gitignore`).

## 4. Build Execution Policy
- Do NOT execute `pio run` or PlatformIO build/flash commands automatically; the developer triggers all builds manually.
