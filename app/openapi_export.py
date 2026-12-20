"""Writes the API contract to specs/001-pack-artwork-checker/contracts/openapi.json.

    python -m app.openapi_export

A test fails if the app's API and the committed contract drift apart, so API changes are always
reviewed as a change to the spec.
"""

import json

from app.config import BASE_DIR

CONTRACT = BASE_DIR / "specs" / "001-pack-artwork-checker" / "contracts" / "openapi.json"


def current_contract() -> str:
    from app.main import app

    return json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"


if __name__ == "__main__":
    CONTRACT.write_text(current_contract())
    print(f"Wrote {CONTRACT}")
