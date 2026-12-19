# Pack Artwork Checker

Checks pack artwork against labelling rules and the product master, and runs each version through a five-step human approval chain with a tamper-evident history.

Built for Pilgrim's build challenge, track 03. See `BUILD_LOG.md` for how it works and why.

## Run locally
```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # fill in your own values
uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000/docs for the API.

With `DATABASE_URL` empty the app uses a local SQLite file. Set it to a Postgres URL (for example Supabase) to use Postgres; the app creates its tables on startup.

## Tests
```bash
pytest -q
```

## Layout
- `app/`: the FastAPI app (`main.py`), settings, database connection, tables, product seeding
- `db/`: SQL applied to Postgres (blocks edits to the audit log)
- `data/`: the track's brief, rules, product master and artworks
- `tests/`: automated tests and the hand-made answer key for A01-A12
