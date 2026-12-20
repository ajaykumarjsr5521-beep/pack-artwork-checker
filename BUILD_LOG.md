# BUILD_LOG

Track: 03, Pack artwork checker
Live link: https://pack-artwork-checker.onrender.com
Repo: https://github.com/ajaykumarjsr5521-beep/pack-artwork-checker

## 1. The problem and who I designed for
Before a pack goes to print, five teams check its artwork by eye and pass files around on WhatsApp and email. Three things go wrong: nobody is sure which file is final, each round takes days because people don't know it's their turn, and one missing mandatory detail (net quantity, MRP, manufacturer address) can stop a whole printed batch.

I designed for two kinds of user:
- **Reviewers** (design lead, brand, regulatory, quality, print vendor). They need to see within seconds what is wrong and where, see whose turn it is, and act in one click.
- **Whoever is accountable later** (a regulator, a manager after a recall). They need a history they can trust: which version was approved, by whom, when, with what comment.

The tool never replaces a reviewer. The automated check finds problems; only the five people can make a version ready to print.

## 2. How the system works
```
 Designer uploads image ──> FastAPI (/api, screens) ──> workflow.py: new version, 5 steps, audit event
                                     │
                                     └─ background task: checking.py
                                           ├─ Gemini API (HTTP): image -> structured fields (JSON)
                                           └─ rules.py (plain Python): fields vs rules.md + product master
                                                  -> findings, each with rule id and panel
 Reviewers ──> approve / reject ──> workflow.py (role, order, uploader, comment checks)
                                     ──> Postgres (Supabase): versions, steps, findings, audit_events (hash chain)
 Anyone ──> history, timings, CSV report, /audit chain check
```
An upload returns at once. The check runs straight after, reading the image with Gemini and then applying the rules, and step 1 becomes active. Each decision is checked on the server, saved, and written to the append-only history in the same transaction.

## 3. Key decisions
| Decision | Options considered | What I picked and why |
|---|---|---|
| Write an answer key before any code | Build first and eyeball output; let a model make the key | A hand-made key for A01-A12 (`tests/expected_check_results.csv`) is the only fair way to count catches, misses and false alarms |
| AI reads, code decides | AI judges the whole label; OCR plus rules only | The model is good at reading a designed label but can be wrong or inconsistent. Fixed rules are repeatable, testable and explain themselves, so pass or fail is always code. AI is used for reading, and for one judgement a rule can't make: whether a claim means the same as an approved one (3.1) |
| Gemini Flash over HTTP | OpenAI vision, Tesseract OCR, Google Cloud Vision OCR | Reads text and returns structured JSON in one call, has a free tier, and copes with layout. Plain OCR gives text but not which text is the MRP or the batch number |
| Model returns text heights for rule 2.1 | OCR bounding boxes; skip 2.1 | One call gives both. Sizes are estimates, so I flag only when MRP or net quantity is under 80% of the ingredient text height |
| Find the product by closest name match | Exact name match; ask the uploader to pick the product | A misspelled name (A07) still finds P3, and the misspelling is reported. An unknown product gets PRODUCT_NOT_IN_MASTER and the general rules still run |
| One CSV row per problem | One row per broken rule | A reviewer fixes problems, not rules; duplicates look like false alarms. The detail names every rule involved |
| Backend: FastAPI (Python) | Django, Node/Express | Small, fast to build, automatic API docs at /docs, and Python suits the image and text work |
| Database: Postgres on Supabase, SQLite locally | MongoDB, Firebase, SQLite only | The data is relational (artwork, versions, steps, findings). Postgres gives partial unique indexes and triggers, which I use for two hard rules. SQLite keeps tests fast and offline; the same tests also pass on Postgres |
| Images stored in the database | Local disk; Supabase Storage or S3 | Free hosts wipe their disk on restart. Artworks are about 100 KB, so a database column is simplest and durable. At scale I'd move to object storage |
| "Only one ready version" enforced by the database | Check it only in Python | A partial unique index refuses a second READY_TO_PRINT version even if a bug or a race slips past the code |
| History: append-only trigger plus hash chain | Normal table; soft deletes; external log service | The trigger stops edits in Postgres; the hash chain lets anyone verify nothing was changed, even by someone with database access |
| All five steps created at upload | Create each step when the previous finishes | Everyone sees the whole chain and who is next; timings are decided_at minus activated_at |
| Findings don't block approval, but approving over them needs a comment | Block approval until clean; ignore findings | The tool supports people, it doesn't overrule them (a finding can be a false alarm). The comment makes an override visible in the history |
| Check runs in the background after upload | Run it inside the upload request | The model call can take several seconds; the upload answers at once and the page shows "running" |
| Cache readings by file fingerprint (SHA-256) | Always call the model | The same file is never paid for twice, and results stay consistent |
| Uploading the identical file again is refused | Allow it | A new version must change something; otherwise approvals restart for nothing |
| A ready version stays ready until a newer one is approved | Supersede it at upload | It may already be printing; it is replaced only when its replacement has all five approvals |
| Server-rendered screens (Jinja) | React single-page app | Fewer moving parts and no separate deploy; the same workflow functions serve the screens and the API |
| Login with signed tokens and PBKDF2 passwords | OAuth, Supabase Auth, JWT library | Standard library only and easy to explain. Demo users per role so reviewers can test permissions |
| Spec-driven development | Code first, document after | Numbered requirements with acceptance criteria (`specs/`) decided what to build; every requirement maps to tests (`traceability.md`), and a test keeps the committed API contract in sync |
| Alembic migrations, run on start | Tables created on startup (my first version) | Schema changes are versioned and reversible; a test fails if a model changes without a migration |
| Validated settings (pydantic-settings) | Reading os.getenv everywhere | One typed place for configuration; production refuses a weak SECRET_KEY or a missing Postgres URL instead of starting unsafely |
| "Your turn" emails via Resend, optional | No notifications; SMTP | Solves "people don't know it's their turn"; a REST call is simple and testable; without a key the notice is only logged, and a failure never blocks review |
| CI on GitHub Actions: lint, types, tests on SQLite and Postgres, Docker build | Tests only on my laptop | Every push proves the code works on the real database type, and the image builds |
| Docker image + Compose | Python only | Same runtime everywhere; reviewers can run app + Postgres with one command |

## 4. Cases I handle
From the brief:
- Every mandatory declaration in rules 1.1 to 1.12, legibility 2.1, spelling 2.2, claims 3.1 to 3.3, each finding naming its rule and panel.
- An artwork I haven't seen: nothing is hard-coded per artwork; the product is matched by name.
- Full review: reject with comment, new version restarts approvals, approve through all five, history with who, when, comments and time per step.
- Permissions: wrong role or out of order is refused; the uploader can't approve their own version (checked by user, not just role); reviewers can't upload.
- Never ready to print without all five approvals; only one ready version per artwork.

Cases I found myself:
- MRP written "MRP Rs 449.00", "₹449" or "MRP Rs. 1,299" all compare as numbers; "Rs 449" without "MRP" is a format error.
- Net quantity in the wrong unit for the product type (an oil in g, A09), litres and kg converted, front and back panels disagreeing.
- "10% Niacinamide" is not a "100%" claim.
- Expiry not after the manufacturing date; dates as "11/2026" or "Nov 2026".
- A "Marketed by" address doesn't count as the manufacturer address (A10); manufacturer address without a PIN code.
- Only one of email or phone for customer care: a warning (the rule prefers both).
- Ingredient misspelled vs missing vs extra vs out of order are told apart.
- Section headings misspelled (A07 "DIRECTONS").
- A claim that rewords an approved claim is shown as a warning for a human to confirm, not silently passed.
- Directions that don't fit the product ("drops", "scalp" on a day cream): a warning, since no numbered rule covers it.
- The model fails, times out or returns broken JSON: retried twice with backoff, then the check is marked failed with the reason, and the version still goes to review by eye (approving then needs a comment).
- Non-image or oversized uploads, and the same file uploaded again.
- Two people deciding at the same moment: row locks; two events at once: an advisory lock keeps the hash chain in order.
- Password guessing: five failed logins for an email from one address pause further attempts.
- The next reviewer is emailed when it becomes their turn (never the uploader); if email fails, review goes on and the failure is recorded.
- Unsafe production settings stop the app at start, with a clear message.

## 5. What didn't work, and where I corrected the AI
What the model got wrong on the real runs (compared field by field with my hand-typed readings in `tests/fixtures/extractions.json`):
- **It folded nearby text into fields.** The MRP came back as "MRP Rs 649.00 (Inclusive of all taxes)", the phone as "1800-000-0000 (Mon-Sat, 10am-6pm)", and labels with a trailing colon. The parsers pull out the number or date and ignore the rest, so no rule fired wrongly.
- **It dropped the "Net Qty:" label** on the back-panel quantity (A02, A07, A09, A11), returning "200 ml" twice. The quantity rules compare values, not labels, so the result was still right.
- **It added full stops** to the last ingredient ("Phenoxyethanol.") and **split one product name over two lines** (A04). Names are compared after trimming punctuation and spaces.
- **It did not fix the planted typo**: A07's "Niacinamde" came back exactly as printed, which is what the spelling rule depends on.
- **The first full run hit Google's capacity limits**: A09 and A10 got HTTP 503 "overloaded" and A11 timed out. I added longer back-off that honours Retry-After, a 2-minute read timeout, a fallback model, and reuse of saved readings, then re-ran: 17 of 17 expected problems, 0 extra findings.
- **The first live upload (A02) showed a false spelling error.** The main model was busy, the fallback model read the brand logo into the name ("PILGRIM Rosemary Hair Growth Oil"), and the name rule called that a misspelling. The real problem on that pack (MRP Rs 499 against 449 in the master) was caught. Fix: the prompt now asks for the name without the brand, and the rule ignores a leading brand word, with a test.

Traps I had to handle along the way:
- A plain "100%" pattern would also match "10%" in "10% Niacinamide Face Serum", so the pattern requires exactly 100.
- Approving the final step could clash with the "one ready version" index while an older version is still ready, so the old version is saved as superseded first, then the new one as ready.
- SQLite returns times without a time zone and Postgres with one; all timing maths normalises to UTC.
- The Postgres history trigger runs per row, so a test that edits an empty table proves nothing; the test adds an event first.
- Google advises against lowering the temperature on Gemini 3 models, so I left it at the default and rely on validation and caching for consistency.

## 6. What's missing or fragile, and what I'd do next
- **Text size (2.1)** relies on the model's estimate of letter height. Next: OCR word boxes for a measured size.
- **Spelling (2.2)** relies on the model copying text exactly; a model can quietly "fix" a typo. The prompt forbids it and the A07 result shows whether it held. Next: a second OCR pass to cross-check.
- **Reworded claims (3.1)** are an AI judgement, so they are warnings for a human, never a pass on their own.
- **Reminders**: the next reviewer gets one email; there is no reminder if they don't act. Next: a daily reminder for steps waiting more than a day.
- **Background checks** run inside the web process; if it restarts mid-check, the version stays "checking" until someone re-runs it (`POST /api/versions/{id}/check`). Next: a job queue.
- **Users**: demo users only; no screen to add users or reset passwords.
- **Login throttling** is kept in memory, which is right for one server; with several servers it would move to the database or Redis.
- Free hosting sleeps when idle, so the first request is slow.

## 7. Rough running cost
- Gemini `gemini-3.8-flash` (Google's price page, Dec 2026): $0.75 per 1M input tokens and $3.75 per 1M output tokens until 31 Dec 2026, then $1.50 and $7.50. There is also a free tier, which covers this project.
- Measured on the live A02 check: 1,517 input tokens (image plus prompt) and 675 output tokens. At the prices above that is about $0.004 per artwork (well under ₹1), about $0.007 at the 2027 prices. The app records the token counts of every check in its history.
- A re-check of the same file costs nothing (cached).
- Hosting (Render) and database (Supabase): free tier.
- At 1,000 artwork checks a month: about $4 a month for the model, about $7.50 at the 2027 prices.

## Assumptions
- The image of an artwork shows the front and back panels together, as in the data.
- The directions text "Apply 2-3 drops on clean skin or scalp" is on every artwork, including correct ones, and no numbered rule covers it. I show it as a warning, not an error.
- Variant lines from the product master ("PA++++, broad spectrum", "72-hour hydration") are not claims.
- A claim that uses a banned word is also an unapproved claim (3.1), unless the product master approves it.
- Findings guide reviewers but don't block them; approving over open findings needs a comment.
- The design lead is a reviewer for designers' uploads; if the design lead uploads, someone else in that role must approve step 1.

## Work log
### Sat 19 Dec
- Read the brief and rules; checked all 13 artworks by hand and wrote the answer key (17 problems in 9 artworks; A01, A08, A12 and A02_v2 clean).
- Set up the FastAPI app, settings from environment variables, database tables, product seeding and the first tests. Tested the schema on a local Postgres.
- Gemini client with retries, JSON validation and tests against a fake server.
- Rule engine, one function per rule; all 13 recorded readings match the answer key.
- Login, five-step approval workflow, background checks, hash-chained history, API and screens. 45 tests pass on SQLite and on Postgres.
### Sun 20 Dec
- Wrote the specs (constitution, requirements with acceptance criteria, plan, data model, tasks, traceability) and worked through the rest in phases against them.
- Code quality: ruff, mypy, pre-commit; CI with tests on SQLite and Postgres (90% coverage).
- Alembic migrations; validated settings; request IDs, JSON logs, security headers, login throttling; "your turn" emails; Docker image and Compose. 62 tests.
- Got a Gemini key and ran all 12 artworks for real: 17 of 17 expected problems caught, 0 extra. Hardened the client against overload errors on the way (retries, Retry-After, fallback model, saved readings).
- Deployed: Supabase Postgres (session pooler) and a Render web service built from the Dockerfile. The first deploy failed because the environment variables were not set, so the app fell back to SQLite. With `APP_ENV=production` set, it refuses to start without a database URL, so that mistake shows at once.
- First live test: uploaded A02, the check found the MRP mismatch, and I fixed the brand-name false alarm it also raised. Added `scripts/approve_chain.py` to run the five approvals for demos.
- Ran the five approvals on A02 v1 with the script: Ready to print, 15 minutes from upload (check done in 3 minutes, approvals 13 minutes later).
### Mon 21 Dec
- TODO (Ajay): add Monday's work (demo video, submission).
