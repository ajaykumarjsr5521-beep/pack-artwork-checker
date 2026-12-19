# Pack Artwork Checker

Checks pack artwork against the labelling rules and the product master in seconds, then takes each version through a five-step human approval chain with a history nobody can quietly change.

Built for Pilgrim's build challenge, track 03. `BUILD_LOG.md` explains how it works and why.

## What it does
- **Upload** an artwork image (front and back panels). Each upload is a new version; nothing is overwritten.
- **Automated check**: Gemini reads the text into structured fields; plain Python rules compare it with `data/rules.md` and `data/product_master.csv`. Every finding names its rule and panel.
- **Approvals** in order: design lead, brand manager, regulatory, quality, print vendor. Only the role whose turn it is can act; the uploader can never approve; rejecting needs a comment; a new version restarts at step 1; only one version per artwork can be ready to print.
- **History**: every event is stored once in a hash chain. `/audit` shows whether the chain is intact.
- **Reports**: CSV per version, or for all artworks (`artwork,error_type,detail`).

## Run locally
```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # then fill in your values
uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000 and log in with one of the demo users below (password = `SEED_USER_PASSWORD` from `.env`). The API is documented at http://127.0.0.1:8000/docs.

| Role | Email |
|---|---|
| Designer | designer@example.com |
| Design lead | design.lead@example.com |
| Brand manager | brand@example.com |
| Regulatory | regulatory@example.com |
| Quality | quality@example.com |
| Print vendor | print.vendor@example.com |
| Admin (sees everything, can re-run checks, cannot approve) | admin@example.com |

## Environment variables
| Name | What it is |
|---|---|
| `DATABASE_URL` | Postgres connection string (Supabase "Session pooler" URI). Empty = local SQLite file |
| `GEMINI_API_KEY` | Google Gemini API key (Google AI Studio). Without it, checks fail with a clear message and reviewers check by eye |
| `GEMINI_MODEL` | Default `gemini-3.8-flash` |
| `GEMINI_THINKING_LEVEL` | Default `low`; empty to use the model's default |
| `SECRET_KEY` | Long random string that signs login tokens |
| `SEED_USER_PASSWORD` | Password for the demo users, created only when the users table is empty |

## Check results for A01-A12
```bash
python -m app.export_results
```
Reads each image with Gemini, applies the rules, writes `output/check_results.csv` (and what the model read, in `output/extractions/`), and prints how the results compare with my hand-made answer key in `tests/expected_check_results.csv`.

## Tests
```bash
pytest -q
```
The tests use recorded readings of the 13 artworks (`tests/fixtures/extractions.json`) instead of calling Gemini, so they are free, fast and repeatable. To run them on Postgres: `TEST_DATABASE_URL=postgresql://... pytest -q`.

## Deploy (Render + Supabase, free tiers)
1. Supabase: new project, then copy Project Settings > Database > Connection string > **Session pooler** URI.
2. Render: New > Blueprint, pick this repo (`render.yaml`), then fill in `DATABASE_URL`, `GEMINI_API_KEY` and `SEED_USER_PASSWORD`. `SECRET_KEY` is generated.
3. Open the URL, log in as the designer and upload the artworks. Tables, products and demo users are created on first start.

The free Render service sleeps when idle; the first request after a break takes about a minute.

## Layout
- `app/main.py`: the app; `app/api.py`: JSON API; `app/web.py` + `app/templates/`: screens
- `app/extraction/`: Gemini client and the fields it must return
- `app/rules.py`: one function per rule
- `app/workflow.py`: upload, approve, reject, with every permission check
- `app/checking.py`: runs extraction + rules after an upload
- `app/audit.py`: hash-chained history and its verification
- `app/models.py`: database tables; `db/`: SQL that blocks edits to history in Postgres
- `tests/`: answer key, recorded readings and tests
