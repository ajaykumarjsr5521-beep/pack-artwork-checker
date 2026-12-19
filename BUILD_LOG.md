# BUILD_LOG

Track: 03, Pack artwork checker
Live link: <url>
Repo: <url>

## 1. The problem and who I designed for
<The problem in my own words. Who the user is and what they need to get done.>

## 2. How the system works
```
<input / upload> --> <API (FastAPI)> --> <rules + AI step> --> <database>
                                   \--> <third-party API over HTTP>
<UI> <-- <API>
```
<Two or three sentences on how data flows between the parts.>

## 3. Key decisions
| Decision | Options considered | What I picked and why |
|---|---|---|
| Write an answer key before any code | Build first and eyeball output; let a model make the key | A hand-made key for A01-A12 (`tests/expected_check_results.csv`) is the only fair way to count catches, misses and false alarms |
| One CSV row per problem | One row per broken rule | A reviewer fixes problems, not rules; duplicates look like false alarms. The detail names every rule involved |
| Backend: FastAPI (Python) | Django, Node/Express | Small, fast to build, automatic API docs at /docs, and Python is best for the image and text work |
| Database: Postgres on Supabase, SQLite locally | MongoDB, Firebase, SQLite only | The data is relational (artwork, versions, steps, findings). Postgres gives partial unique indexes and triggers, which I use for two hard rules. SQLite keeps tests fast and offline |
| Create tables on startup | Alembic migrations | Fewer moving parts for a weekend build; I'd switch to Alembic once the schema has to change on a live database |
| "Only one ready version" enforced by the database | Check it only in Python | A partial unique index refuses a second READY_TO_PRINT version even if a bug or a race slips past the code |
| Audit log append-only, by trigger plus hash chain | Normal table; or a separate logging service | The trigger stops edits in Postgres; the hash chain lets anyone verify nothing was changed, even by someone with database access |
| All five approval steps created when a version is uploaded | Create each step only when the previous one finishes | The whole chain is visible from the start, and "how long did each step take" is just decided_at minus activated_at | | |

## 4. Cases I handle
From the brief:
-
Cases I found myself:
-

## 5. What didn't work, and where I corrected the AI
-

## 6. What's missing or fragile, and what I'd do next
-

## 7. Rough running cost
- AI API spend per run: <amount>
- Hosting and database: free tier
- Estimated monthly cost at <volume>: <amount>

## Assumptions
- The directions text "Apply 2-3 drops on clean skin or scalp" is on every artwork, including correct ones, and no numbered rule covers it. I show it as a warning, not an error.
- Variant lines from the product master ("PA++++, broad spectrum", "72-hour hydration") are not claims.

## Work log
### Sat 19 Dec
- Read the brief and rules; checked all 13 artworks by hand and wrote the answer key (17 problems in 9 artworks; A01, A08, A12 and A02_v2 clean).
- Set up the FastAPI app, settings from environment variables, database tables, product seeding from the CSV and the first tests.
- Tested the schema on a local Postgres: the second READY_TO_PRINT version is refused, and UPDATE or DELETE on audit_events raises an error.
### Sun 20 Dec
-
### Mon 21 Dec
-
