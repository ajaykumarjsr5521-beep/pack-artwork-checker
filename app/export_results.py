"""Builds output/check_results.csv for A01-A12 straight from the image files, and compares it
with my hand-made answer key. Needs GEMINI_API_KEY in .env.

    python -m app.export_results           # re-uses readings already saved in output/extractions/
    python -m app.export_results --fresh   # reads every image again
"""

import csv
import hashlib
import json
import re
import sys
from collections import Counter

from app.config import BASE_DIR, DATA_DIR
from app.extraction.gemini import ExtractionError, get_extractor
from app.extraction.schema import Extraction
from app.models import Product
from app.reports import rows_for_findings, to_csv
from app.rules import run_rules
from app.seed import read_products_csv

OUTPUT = BASE_DIR / "output"
KEY = BASE_DIR / "tests" / "expected_check_results.csv"


def compare(rows: list[list[str]]) -> None:
    def by_artwork(items):
        out: dict[str, Counter] = {}
        for artwork, error_type, *_ in items:
            out.setdefault(artwork, Counter())
            if error_type != "NONE":
                out[artwork][error_type] += 1
        return out

    with open(KEY, newline="", encoding="utf-8") as f:
        expected = by_artwork([[r["artwork"], r["error_type"]] for r in csv.DictReader(f)])
    found = by_artwork(rows)
    caught = missed = false_alarms = 0
    for artwork in sorted(expected):
        exp, got = expected[artwork], found.get(artwork, Counter())
        caught += sum((exp & got).values())
        miss, extra = exp - got, got - exp
        missed += sum(miss.values())
        false_alarms += sum(extra.values())
        if miss or extra:
            print(f"  {artwork}: missed {dict(miss) or '-'}, extra {dict(extra) or '-'}")
    print(f"Caught {caught} of {caught + missed} expected problems; {false_alarms} extra findings.")


def load_saved(path, sha256: str) -> Extraction | None:
    """A reading saved by an earlier run of the same image, or None."""
    if not path.exists():
        return None
    data = json.loads(path.read_text())
    if "extraction" in data:  # current format: only re-used if the image is unchanged
        return Extraction.model_validate(data["extraction"]) if data.get("sha256") == sha256 else None
    return Extraction.model_validate(data)  # first-run format (no fingerprint)


def main() -> int:
    extractor = get_extractor()
    if extractor is None:
        print("GEMINI_API_KEY is not set. Add it to .env and run again.")
        return 1
    products = [Product(**row) for row in read_products_csv()]  # not saved, just used by the rules
    files = sorted(
        p for p in (DATA_DIR / "artworks").glob("A*.png") if re.match(r"A\d\d_", p.name) and "_v2_" not in p.name
    )
    (OUTPUT / "extractions").mkdir(parents=True, exist_ok=True)
    rows = []
    fresh = "--fresh" in sys.argv
    for path in files:
        code = path.name[:3]
        image = path.read_bytes()
        saved = OUTPUT / "extractions" / f"{code}.json"
        extraction = None if fresh else load_saved(saved, hashlib.sha256(image).hexdigest())
        if extraction is None:
            try:
                extraction = extractor.extract(image, "image/png")
            except ExtractionError as e:
                print(f"{code}: could not read ({e})")
                rows.append([code, "CHECK_FAILED", str(e)])
                continue
            # Saved so I can see exactly what the model read, and so a re-run doesn't pay again.
            record = {
                "sha256": hashlib.sha256(image).hexdigest(),
                "model": extractor.last_model,
                "extraction": extraction.model_dump(),
            }
            saved.write_text(json.dumps(record, indent=2, ensure_ascii=False))
        _, issues = run_rules(extraction, products, claim_checker=extractor)
        rows += rows_for_findings(code, issues)
        print(f"{code}: {sum(1 for i in issues if i.severity == 'ERROR')} problems")
    (OUTPUT / "check_results.csv").write_text(to_csv(rows))
    print(f"Wrote {OUTPUT / 'check_results.csv'}")
    compare(rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
