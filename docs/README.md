# Basketball Sim engineering documents

These documents describe the research and proposed implementation of Basketball
Sim as a persistent, server-owned basketball world. A browser or other client
may observe the world; it does not own its clock or control whether it runs.

## Start here

Read [Project Memory and Handoff](./PROJECT_MEMORY_AND_HANDOFF.md) first for
the current verified source, deployed system, infrastructure, data counts,
calibration evidence, limitations, and next action. The dated documents below
preserve earlier research and design decisions; their status statements may be
historical or superseded.

## Reading order

1. [01 — Basketball knowledge, rules and simulation research](./01.md)
2. [02 — World architecture and product boundaries](./02-world-architecture.md)
3. [03 — Match engine and basketball state model](./03-match-engine.md)
4. [04 — Durable data and event persistence](./04-data-and-persistence.md)
5. [05 — Runtime, machine and operations](./05-runtime-and-operations.md)
6. [06 — Build sequence and acceptance tests](./06-build-and-validation-plan.md)
7. [07 — Technology stack decision](./07-technology-stack.md)
8. [08 — NBA-first data and world-time plan](./08-nba-first-world-plan.md)
9. [09 — Progress and stack status](./09-progress-and-stack-status.md)
10. [10 — Engineering direction reset](./10-engineering-direction-reset.md)
11. [11 — Technology decision register](./11-technology-decision-register.md)
12. [12 — Runtime setup and operator guide](./12-runtime-setup.md)
13. [Observer API reference](./api-reference.md)
14. [API security and access-control review](./api-security-review.md)
15. [Real-time streaming architecture](./realtime-streaming-architecture.md)
16. [Frontend data integration map](./frontend-data-integration-map.md)
17. [API implementation roadmap](./api-implementation-roadmap.md)

## Status and use

- `01.md` is the initial research baseline, not a fully source-audited rules
  specification.
- Documents 02–06 are engineering proposals for discussion and implementation.
- Document 07 is the proposed complete stack and records why the simulation,
  database, messaging, analytical, and rendering layers are separate.
- Document 08 records the selected generated-schedule/real-world-time direction
  and the NBA data, timing, and AWS prerequisites still to resolve.
- Document 09 is a historical 7 December 2026 implementation checkpoint. Its
  infrastructure and deployment status is superseded by the project memory.
- Document 10 re-evaluates the system, compares serious architecture
  alternatives, selects the initial modular-monolith direction, and records
  reusable, modified, and deferred components.
- Document 11 is the major technology choice log. It records alternatives,
  risks, evidence triggers, and deferred decisions.
- The observer API documents inventory existing source behavior; the security,
  streaming, and integration documents distinguish verified behavior from
  recommendations. The roadmap stages future work; none of those proposals is
  implemented by the documentation task.
- NBA rules and tournament formats are versioned inputs. Verify the applicable
  official edition before enabling a competition season.
- Player identities, real statistics, team names, logos and images have separate
  data-rights questions. The simulator should not assume that public access
  grants redistribution or commercial-use rights.
- The architecture intentionally starts as a small, supervised runtime rather
  than a set of microservices. Split components only when measurements or
  operational requirements justify it.

## Current source checks

The following primary sources were checked on 7 December 2026:

- [2026–27 NBA Official Playing Rules](https://ak-static.cms.nba.com/wp-content/uploads/sites/4/2026/10/2026-27-Official-NBA-Playing-Rules.pdf)
- [NBA Official Rulebook portal](https://official.nba.com/rulebook/)
- [Emirates NBA Cup 101](https://www.nba.com/news/nba-cup-101)
- [FIBA official basketball rules downloads](https://about.fiba.basketball/en/services/resource-hub/downloads)
- [NBA.com Terms of Use](https://www.nba.com/termsofuse)
- [Python asyncio documentation](https://docs.python.org/3/library/asyncio.html)
- [PostgreSQL constraints](https://www.postgresql.org/docs/current/ddl-constraints.html)
- [PostgreSQL backup and restore](https://www.postgresql.org/docs/current/backup.html)

The 2026–27 NBA rulebook is newer than the 2025–26 edition referenced in the
initial research. Documents that translate rules into executable behavior must
cite the exact current rule and section, and should not rely on summaries here.
