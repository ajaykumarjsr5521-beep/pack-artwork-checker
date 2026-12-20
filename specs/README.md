# Specs

This project is built spec-first. Every feature starts as a written spec with numbered requirements and acceptance criteria, then a technical plan, then a task list. Code and tests point back to the requirement IDs.

| File | What it holds |
|---|---|
| [constitution.md](constitution.md) | Principles every change must follow |
| [001-pack-artwork-checker/spec.md](001-pack-artwork-checker/spec.md) | What and why: users, stories, requirements (FR/NFR), acceptance criteria |
| [001-pack-artwork-checker/plan.md](001-pack-artwork-checker/plan.md) | How: architecture, stack, decisions |
| [001-pack-artwork-checker/data-model.md](001-pack-artwork-checker/data-model.md) | Tables, states and invariants |
| [001-pack-artwork-checker/contracts/](001-pack-artwork-checker/contracts/) | API contract (OpenAPI, generated from the app) |
| [001-pack-artwork-checker/tasks.md](001-pack-artwork-checker/tasks.md) | Phased task list with status |
| [001-pack-artwork-checker/traceability.md](001-pack-artwork-checker/traceability.md) | Which tests prove which requirement |

Workflow for a change: update `spec.md` (requirement + acceptance criteria) -> update `plan.md` if the design changes -> add tasks -> write the failing test -> implement -> tick the task and update `traceability.md`.
