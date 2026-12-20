# Constitution

Principles that every change to this project must respect. If a change needs to break one, the spec must say why.

1. **Humans approve, software checks.** No code path may mark a version ready to print without all required human approvals. Automated findings inform; they never approve or reject.
2. **AI reads, rules decide.** A model may extract text or answer a narrow question (does this claim mean the same as an approved one?). Pass or fail is decided by deterministic, tested code.
3. **Every finding is explainable.** Each finding names its rule, its panel and the evidence.
4. **History is append-only.** Events are never updated or deleted. The hash chain must verify.
5. **Rules live in one place.** Permissions and workflow rules are enforced on the server in `app/workflow.py`, never only in the UI. Hard invariants are also enforced by the database.
6. **Spec first, test first.** A requirement has an ID and acceptance criteria before code. Each requirement has at least one automated test.
7. **Secrets never in the repo.** Configuration comes from environment variables; `.env` is ignored.
8. **Free to run.** Everything runs on free tiers; a re-check of the same file costs nothing.
9. **Simple enough to explain.** Prefer the standard library and small functions over clever abstractions.
