"""The API matches the contract committed in specs/ (regenerate with: python -m app.openapi_export)."""

from app.openapi_export import CONTRACT, current_contract


def test_api_matches_committed_contract():
    assert CONTRACT.read_text() == current_contract(), "API changed: run 'python -m app.openapi_export' and commit"
