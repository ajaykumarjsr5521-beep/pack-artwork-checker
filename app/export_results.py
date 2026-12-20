"""Builds output/check_results.csv for A01-A12 straight from the image files, and compares it
with my hand-made answer key. Needs GEMINI_API_KEY in .env.

    python -m app.export_results
"""

import csv
import json
import re
import sys
from collections import Counter

from app.config import BASE_DIR, DATA_DIR
from app.extraction.gemini import ExtractionError, get_extractor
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
    for path in files:
        code = path.name[:3]
        try:
            extraction = extractor.extract(path.read_bytes(), "image/png")
        except ExtractionError as e:
            print(f"{code}: could not read ({e})")
            rows.append([code, "CHECK_FAILED", str(e)])
            continue
        # Saved so I can see exactly what the model read when a result looks wrong.
        (OUTPUT / "extractions" / f"{code}.json").write_text(
            json.dumps(extraction.model_dump(), indent=2, ensure_ascii=False)
        )
        _, issues = run_rules(extraction, products, claim_checker=extractor)
        rows += rows_for_findings(code, issues)
        print(f"{code}: {sum(1 for i in issues if i.severity == 'ERROR')} problems")
    (OUTPUT / "check_results.csv").write_text(to_csv(rows))
    print(f"Wrote {OUTPUT / 'check_results.csv'}")
    compare(rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
