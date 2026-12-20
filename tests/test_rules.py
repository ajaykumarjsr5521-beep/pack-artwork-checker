"""Runs the rule engine on recorded readings of each artwork and compares with the hand-made answer key."""

import csv
import json
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.extraction.schema import ClaimMeaning, Extraction
from app.rules import ERROR, WARNING, parse_month_year, parse_mrp, parse_quantity, run_rules
from app.seed import read_products_csv

HERE = Path(__file__).parent
FIXTURES = json.loads((HERE / "fixtures" / "extractions.json").read_text())
PRODUCTS = [SimpleNamespace(**p) for p in read_products_csv()]


def expected_types() -> dict[str, Counter]:
    out: dict[str, Counter] = {}
    for name in ("expected_check_results.csv", "expected_extra.csv"):
        with open(HERE / name, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                out.setdefault(row["artwork"], Counter())
                if row["error_type"] != "NONE":
                    out[row["artwork"]][row["error_type"]] += 1
    return out


EXPECTED = expected_types()


@pytest.mark.parametrize("artwork", sorted(FIXTURES))
def test_matches_answer_key(artwork):
    _, issues = run_rules(Extraction.model_validate(FIXTURES[artwork]), PRODUCTS)
    found = Counter(i.error_type for i in issues if i.severity == ERROR)
    assert found == EXPECTED[artwork], [i.detail for i in issues if i.severity == ERROR]


def test_every_issue_names_a_rule():
    for data in FIXTURES.values():
        _, issues = run_rules(Extraction.model_validate(data), PRODUCTS)
        assert all(i.rule_id for i in issues)


def test_misspelled_name_still_finds_the_product():
    product, _ = run_rules(Extraction.model_validate(FIXTURES["A07"]), PRODUCTS)
    assert product.code == "P3"


def test_brand_name_in_front_of_product_name_is_not_a_spelling_error():
    data = dict(FIXTURES["A02"])
    data["product_name"] = {"text": "PILGRIM Rosemary Hair Growth Oil", "panel": "FRONT"}
    product, issues = run_rules(Extraction.model_validate(data), PRODUCTS)
    assert product.code == "P2"
    assert not [i for i in issues if i.rule_id in ("1.1", "2.2") and "Product name" in i.detail]


def test_unknown_product_is_reported_and_generic_rules_still_run():
    data = dict(FIXTURES["A01"])
    data["product_name"] = {"text": "Lavender Night Balm", "panel": "FRONT"}
    data["batch_no"] = None
    product, issues = run_rules(Extraction.model_validate(data), PRODUCTS)
    types = {i.error_type for i in issues}
    assert product is None
    assert "PRODUCT_NOT_IN_MASTER" in types and "MISSING_BATCH_NO" in types


def test_rupee_symbol_is_accepted():
    assert parse_mrp("₹449") == 449
    assert parse_mrp("MRP Rs. 1,299.00") == 1299
    assert parse_mrp("Rs 449") is None  # missing the word MRP


def test_quantities_and_dates():
    assert parse_quantity("Net Qty: 1 l") == (1000, "liquid")
    assert parse_quantity("200 g") == (200, "solid")
    assert parse_month_year("Nov 2026") == (2026, 11)
    assert parse_month_year("11/2026") == (2026, 11)
    assert parse_month_year("2026") is None


def test_expiry_before_manufacture_is_caught():
    data = dict(FIXTURES["A01"], expiry_date="10/2026")
    _, issues = run_rules(Extraction.model_validate(data), PRODUCTS)
    assert "EXPIRY_BEFORE_MFG" in {i.error_type for i in issues}


def test_front_and_back_quantity_must_agree_without_master():
    data = dict(
        FIXTURES["A01"],
        product_name={"text": "Unknown thing"},
        net_quantity=[{"text": "30 ml", "panel": "FRONT"}, {"text": "50 ml", "panel": "BACK"}],
    )
    _, issues = run_rules(Extraction.model_validate(data), PRODUCTS)
    assert "NET_QUANTITY_PANELS_DIFFER" in {i.error_type for i in issues}


def test_ten_percent_is_not_a_hundred_percent_claim():
    data = dict(FIXTURES["A03"], net_quantity=FIXTURES["A01"]["net_quantity"])
    _, issues = run_rules(Extraction.model_validate(data), PRODUCTS)
    assert "ABSOLUTE_CLAIM" not in {i.error_type for i in issues}


class SaysSameMeaning:
    def same_meaning(self, claim, approved):
        return ClaimMeaning(same_meaning=True, matches=approved[0], reason="same idea")


def test_reworded_claim_is_a_warning_when_ai_agrees():
    data = dict(FIXTURES["A01"], claims=["Gives your skin a radiant boost"])
    _, issues = run_rules(Extraction.model_validate(data), PRODUCTS, claim_checker=SaysSameMeaning())
    assert [(i.error_type, i.severity) for i in issues if i.rule_id == "3.1"] == [("CLAIM_REWORDED", WARNING)]


def test_banned_claim_is_never_sent_to_ai():
    _, issues = run_rules(Extraction.model_validate(FIXTURES["A04"]), PRODUCTS, claim_checker=SaysSameMeaning())
    assert "UNAPPROVED_CLAIM" in {i.error_type for i in issues}
