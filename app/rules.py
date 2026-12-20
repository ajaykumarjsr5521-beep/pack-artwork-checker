"""The rule engine: plain Python that compares what was read from the artwork with
rules.md and the product master. Every finding names the rule it comes from.

Each rule is one small function registered with @rule. To add a rule: write a function
that returns a list of Issue, decorate it, add a test.
"""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from difflib import SequenceMatcher
from typing import Protocol

from app.extraction.schema import ClaimMeaning, Extraction

ERROR, WARNING = "ERROR", "WARNING"


@dataclass
class Issue:
    rule_id: str
    error_type: str
    detail: str
    panel: str | None = None
    severity: str = ERROR


# ---------------------------------------------------------------- helpers
def norm(text: str | None) -> str:
    """Lower case, single spaces, no surrounding punctuation: for fair comparisons."""
    return re.sub(r"\s+", " ", (text or "").lower()).strip(" .,:;")


BRAND_PREFIX_RE = re.compile(r"^\s*pilgrim\b[\s:|.,-]*", re.IGNORECASE)


def without_brand(text: str) -> str:
    """The brand logo is not part of the product name; drop it if the reader included it."""
    return BRAND_PREFIX_RE.sub("", text or "", count=1)


def similarity(a: str, b: str) -> float:
    """0.0 to 1.0. 'Niacinamde' vs 'Niacinamide' is about 0.95."""
    return SequenceMatcher(None, norm(a), norm(b)).ratio()


QTY_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(ml|l|g|kg)\b", re.I)
LIQUID, SOLID = "liquid", "solid"


def parse_quantity(text: str | None) -> tuple[float, str] | None:
    """'Net Qty: 30 ml' -> (30.0, 'liquid'). Litres and kg are converted to ml and g."""
    m = QTY_RE.search(text or "")
    if not m:
        return None
    value, unit = float(m.group(1)), m.group(2).lower()
    if unit in ("l", "kg"):
        value *= 1000
    return value, (LIQUID if unit in ("ml", "l") else SOLID)


MRP_RE = re.compile(r"(?:\bMRP\b[:\s]*)?(Rs\.?|₹|INR)\s*([\d,]+(?:\.\d{1,2})?)", re.I)


def parse_mrp(text: str | None) -> float | None:
    """'MRP Rs 649.00' or '₹649' -> 649.0; None if the format is not one the rule allows."""
    m = MRP_RE.search(text or "")
    if not m:
        return None
    has_mrp_word = "mrp" in (text or "").lower()
    if not has_mrp_word and m.group(1) != "₹":
        return None  # a bare "Rs 649" is not "MRP Rs 649"
    return float(m.group(2).replace(",", ""))


MONTHS = {
    m: i
    for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)
}


def parse_month_year(text: str | None) -> tuple[int, int] | None:
    """'11/2026', '11-2026', 'Nov 2026', 'NOV/2026' -> (2026, 11). None if no month and year."""
    t = (text or "").strip().lower()
    m = re.search(r"\b(0?[1-9]|1[0-2])\s*[/\-.]\s*(20\d{2})\b", t)
    if m:
        return int(m.group(2)), int(m.group(1))
    m = re.search(r"\b([a-z]{3})[a-z]*\.?\s*[/\-]?\s*(20\d{2})\b", t)
    if m and m.group(1) in MONTHS:
        return int(m.group(2)), MONTHS[m.group(1)]
    return None


def panels(items) -> str:
    names = sorted({i.panel for i in items if i.panel})
    return " and ".join(names) if names else "pack"


# ---------------------------------------------------------------- registry
RuleFn = Callable[["CheckInput"], list[Issue]]
RULES: list[RuleFn] = []


def rule(fn: RuleFn) -> RuleFn:
    RULES.append(fn)
    return fn


class ProductLike(Protocol):
    """What the rules need from a product: a Product row, or any object with these fields (read only)."""

    @property
    def code(self) -> str: ...
    @property
    def name(self) -> str: ...
    @property
    def net_quantity(self) -> str: ...
    @property
    def mrp_inr(self) -> Decimal | float: ...
    @property
    def ingredients(self) -> list[str]: ...
    @property
    def approved_claims(self) -> list[str]: ...


class ClaimChecker(Protocol):
    """Answers rule 3.1's question. The Gemini extractor implements it."""

    def same_meaning(self, claim: str, approved: list[str]) -> ClaimMeaning: ...


@dataclass
class CheckInput:
    ex: Extraction
    product: ProductLike | None
    claim_checker: ClaimChecker | None = None  # None = no AI available


# ---------------------------------------------------------------- 1. mandatory declarations
@rule
def product_name(c: CheckInput) -> list[Issue]:
    name = c.ex.product_name
    if name is None or not without_brand(name.text).strip():
        return [Issue("1.1", "MISSING_PRODUCT_NAME", "No product name found", "FRONT")]
    if c.product is None:
        return [
            Issue(
                "1.1",
                "PRODUCT_NOT_IN_MASTER",
                f"Product name '{name.text}' does not match any product in the master",
                name.panel,
            )
        ]
    printed = without_brand(name.text)
    if norm(printed) == norm(c.product.name):
        return []
    if similarity(printed, c.product.name) >= 0.85:
        return [
            Issue(
                "2.2",
                "SPELLING_ERROR",
                f"Product name reads '{name.text}', master ({c.product.code}) is '{c.product.name}' (also rule 1.1)",
                name.panel,
            )
        ]
    return [
        Issue(
            "1.1",
            "PRODUCT_NAME_MISMATCH",
            f"Product name reads '{name.text}', master ({c.product.code}) is '{c.product.name}'",
            name.panel,
        )
    ]


@rule
def net_quantity(c: CheckInput) -> list[Issue]:
    items = c.ex.net_quantity
    master = f" master ({c.product.code}) says {c.product.net_quantity}" if c.product else ""
    if not items:
        return [Issue("1.2", "MISSING_NET_QUANTITY", f"No net quantity on the front or back panel;{master}")]
    issues, parsed = [], []
    for item in items:
        q = parse_quantity(item.text)
        if q is None:
            issues.append(
                Issue(
                    "1.2",
                    "NET_QUANTITY_FORMAT",
                    f"'{item.text}' is not a number plus unit (ml, l, g or kg)",
                    item.panel,
                )
            )
        else:
            parsed.append((item, q))
    expected = parse_quantity(c.product.net_quantity) if c.product is not None else None
    if c.product is not None and expected is not None and parsed:
        wrong_unit = [(i, q) for i, q in parsed if q[1] != expected[1]]
        wrong_value = [(i, q) for i, q in parsed if q[1] == expected[1] and q[0] != expected[0]]
        if wrong_unit:
            shown = sorted({i.text.replace("Net Qty:", "").strip() for i, _ in wrong_unit})
            kind = (
                "a liquid must be in ml or l" if expected[1] == LIQUID else "a cream, gel or solid must be in g or kg"
            )
            issues.append(
                Issue(
                    "1.2",
                    "NET_QUANTITY_WRONG_UNIT",
                    f"Net quantity is '{', '.join(shown)}' on the {panels([i for i, _ in wrong_unit])}; "
                    f"{kind},{master}",
                    wrong_unit[0][0].panel,
                )
            )
        if wrong_value:
            issues.append(
                Issue(
                    "1.2",
                    "NET_QUANTITY_MISMATCH",
                    f"Net quantity '{wrong_value[0][0].text}' on the {panels([i for i, _ in wrong_value])};{master}",
                    wrong_value[0][0].panel,
                )
            )
        if wrong_unit or wrong_value:
            return issues
    if len({q for _, q in parsed}) > 1:
        issues.append(
            Issue(
                "1.2",
                "NET_QUANTITY_PANELS_DIFFER",
                "Front and back show different net quantities: "
                + ", ".join(f"{i.panel}: '{i.text}'" for i, _ in parsed),
            )
        )
    return issues


@rule
def mrp(c: CheckInput) -> list[Issue]:
    if c.ex.mrp is None or not c.ex.mrp.text.strip():
        return [Issue("1.3", "MISSING_MRP", "No MRP printed")]
    value = parse_mrp(c.ex.mrp.text)
    if value is None:
        return [
            Issue("1.3", "MRP_FORMAT", f"MRP '{c.ex.mrp.text}' is not written as 'MRP Rs X' or '₹X'", c.ex.mrp.panel)
        ]
    if c.product is not None and abs(value - float(c.product.mrp_inr)) > 0.001:
        return [
            Issue(
                "1.3",
                "MRP_MISMATCH",
                f"Pack shows '{c.ex.mrp.text}', master ({c.product.code}) says {float(c.product.mrp_inr):g}",
                c.ex.mrp.panel,
            )
        ]
    return []


@rule
def tax_inclusive(c: CheckInput) -> list[Issue]:
    text = norm(c.ex.tax_inclusive_text) + " " + norm(c.ex.mrp.text if c.ex.mrp else "")
    if "inclusive of all taxes" in text or "incl. of all taxes" in text:
        return []
    return [
        Issue(
            "1.4",
            "MISSING_TAX_INCLUSIVE",
            "'Inclusive of all taxes' is missing next to the MRP",
            c.ex.mrp.panel if c.ex.mrp else None,
        )
    ]


@rule
def batch_number(c: CheckInput) -> list[Issue]:
    if not (c.ex.batch_no or "").strip():
        return [Issue("1.5", "MISSING_BATCH_NO", "No 'Batch No.' printed")]
    if not norm(c.ex.batch_label).startswith("batch no"):
        return [Issue("1.5", "BATCH_LABEL", f"Batch number is labelled '{c.ex.batch_label}', not 'Batch No.'")]
    return []


@rule
def dates(c: CheckInput) -> list[Issue]:
    issues = []
    mfg = parse_month_year(c.ex.mfg_date)
    if not (c.ex.mfg_date or "").strip():
        issues.append(Issue("1.6", "MISSING_MFG_DATE", "No manufacturing date printed"))
    elif mfg is None:
        issues.append(Issue("1.6", "MFG_DATE_FORMAT", f"Manufacturing date '{c.ex.mfg_date}' has no month and year"))

    exp = parse_month_year(c.ex.expiry_date)
    if not (c.ex.expiry_date or "").strip():
        issues.append(Issue("1.7", "MISSING_EXPIRY", "No 'Use before' or 'Expiry' date printed"))
        return issues
    label = norm(c.ex.expiry_label)
    if not (label.startswith("use before") or label.startswith("expiry") or label.startswith("exp")):
        issues.append(
            Issue("1.7", "EXPIRY_LABEL", f"Expiry is labelled '{c.ex.expiry_label}', not 'Use before' or 'Expiry'")
        )
    if exp is None:
        issues.append(Issue("1.7", "EXPIRY_FORMAT", f"Expiry '{c.ex.expiry_date}' has no month and year"))
    elif mfg is not None and exp <= mfg:
        issues.append(
            Issue(
                "1.7",
                "EXPIRY_BEFORE_MFG",
                f"Expiry {c.ex.expiry_date} is not after the manufacturing date {c.ex.mfg_date}",
            )
        )
    return issues


PIN_RE = re.compile(r"\b[1-9]\d{5}\b")


@rule
def manufacturer(c: CheckInput) -> list[Issue]:
    name, address = (c.ex.manufacturer_name or "").strip(), (c.ex.manufacturer_address or "").strip()
    if not name or not address:
        note = " (only a 'Marketed by' line is shown)" if c.ex.marketed_by else ""
        return [Issue("1.8", "MISSING_MANUFACTURER", f"No manufacturer name and address{note}", "BACK")]
    if not PIN_RE.search(address):
        return [
            Issue(
                "1.8", "MANUFACTURER_ADDRESS_INCOMPLETE", f"Manufacturer address has no PIN code: '{address}'", "BACK"
            )
        ]
    return []


@rule
def licence(c: CheckInput) -> list[Issue]:
    if not (c.ex.licence_no or "").strip():
        return [Issue("1.9", "MISSING_LICENCE_NO", "No manufacturing licence number", "BACK")]
    return []


@rule
def customer_care(c: CheckInput) -> list[Issue]:
    email, phone = (c.ex.customer_care_email or "").strip(), (c.ex.customer_care_phone or "").strip()
    if not email and not phone:
        return [Issue("1.10", "MISSING_CUSTOMER_CARE", "No customer care email or phone", "BACK")]
    if not (email and phone):
        return [
            Issue(
                "1.10",
                "CUSTOMER_CARE_PARTIAL",
                "Only one of email or phone is given; both are preferred",
                "BACK",
                WARNING,
            )
        ]
    return []


@rule
def ingredients(c: CheckInput) -> list[Issue]:
    if c.product is None:
        return []
    printed = c.ex.ingredients
    if not printed:
        return [Issue("1.11", "MISSING_INGREDIENTS", "No ingredient list found", "BACK")]
    master = list(c.product.ingredients)
    issues, used, order = [], set(), []
    for item in printed:
        # Find the closest master ingredient not already matched.
        best_i, best_score = None, 0.0
        for i, m in enumerate(master):
            if i not in used and similarity(item, m) > best_score:
                best_i, best_score = i, similarity(item, m)
        if best_i is not None and best_score >= 0.85:
            used.add(best_i)
            order.append(best_i)
            if norm(item) != norm(master[best_i]):
                issues.append(
                    Issue("2.2", "SPELLING_ERROR", f"Ingredient '{item}' should be '{master[best_i]}'", "BACK")
                )
        else:
            issues.append(
                Issue(
                    "1.11",
                    "INGREDIENT_EXTRA",
                    f"'{item}' is not in the master ingredient list for {c.product.code}",
                    "BACK",
                )
            )
    for i, m in enumerate(master):
        if i not in used:
            issues.append(
                Issue(
                    "1.11",
                    "INGREDIENT_MISSING",
                    f"'{m}' (no. {i + 1} in the {c.product.code} master list) is missing from the ingredient list",
                    "BACK",
                )
            )
    if order != sorted(order):
        issues.append(
            Issue("1.11", "INGREDIENT_ORDER", f"Ingredients are not in the master order: {', '.join(master)}", "BACK")
        )
    return issues


@rule
def directions_and_caution(c: CheckInput) -> list[Issue]:
    issues = []
    if not (c.ex.directions or "").strip():
        issues.append(Issue("1.12", "MISSING_DIRECTIONS", "No directions for use", "BACK"))
    if not (c.ex.caution or "").strip():
        issues.append(Issue("1.12", "MISSING_CAUTION", "No cautions", "BACK"))
    return issues


SKIN_WORDS = ("face", "cream", "moisturiser", "moisturizer", "sunscreen", "serum", "wash")
NOT_DROPS = ("cream", "moisturiser", "moisturizer", "sunscreen", "shampoo", "wash")


@rule
def directions_fit_product(c: CheckInput) -> list[Issue]:
    """Not a numbered rule, so only a WARNING for the reviewer: directions that don't suit the product."""
    name = norm(c.product.name if c.product else (c.ex.product_name.text if c.ex.product_name else ""))
    directions = norm(c.ex.directions)
    if not directions:
        return []
    reasons = []
    if "scalp" in directions and any(w in name for w in SKIN_WORDS) and "hair" not in name:
        reasons.append("mention the scalp on a skin product")
    if "drops" in directions and any(w in name for w in NOT_DROPS):
        reasons.append("say 'drops' for a product that isn't used in drops")
    if not reasons:
        return []
    return [
        Issue(
            "1.12",
            "DIRECTIONS_MAY_NOT_FIT",
            f"Directions {' and '.join(reasons)}: '{c.ex.directions}'",
            "BACK",
            WARNING,
        )
    ]


# ---------------------------------------------------------------- 2. legibility
@rule
def text_size(c: CheckInput) -> list[Issue]:
    """Rule 2.1: MRP and net quantity at least as large as the ingredient text.
    Sizes are estimates, so a 20% margin avoids false alarms from small measuring errors."""
    base = c.ex.ingredients_text_height_px
    if not base:
        return [
            Issue("2.1", "LEGIBILITY_NOT_CHECKED", "Text sizes were not available, check sizes by eye", None, WARNING)
        ]
    issues = []
    if c.ex.mrp and c.ex.mrp.text_height_px and c.ex.mrp.text_height_px < 0.8 * base:
        issues.append(
            Issue(
                "2.1",
                "TEXT_TOO_SMALL",
                f"'{c.ex.mrp.text}' is printed smaller than the ingredient list text "
                f"(about {c.ex.mrp.text_height_px:g}px vs {base:g}px)",
                c.ex.mrp.panel,
            )
        )
    sizes = [q.text_height_px for q in c.ex.net_quantity if q.text_height_px]
    if sizes and max(sizes) < 0.8 * base:
        issues.append(
            Issue(
                "2.1",
                "TEXT_TOO_SMALL",
                f"Net quantity is printed smaller than the ingredient list text (about {max(sizes):g}px vs {base:g}px)",
            )
        )
    return issues


EXPECTED_HEADINGS = ["DIRECTIONS", "INGREDIENTS", "CAUTION"]


@rule
def heading_spelling(c: CheckInput) -> list[Issue]:
    issues = []
    for heading in c.ex.headings:
        if norm(heading) in {norm(h) for h in EXPECTED_HEADINGS}:
            continue
        best = max(EXPECTED_HEADINGS, key=lambda h: similarity(heading, h))
        if similarity(heading, best) >= 0.75:
            issues.append(Issue("2.2", "SPELLING_ERROR", f"Section heading '{heading}' should be '{best}'", "BACK"))
    return issues


# ---------------------------------------------------------------- 3. claims
MEDICAL_RE = re.compile(
    r"\b(cure[sd]?|treat(s|ment|ments)?|heal(s|ing)?|prevent(s)?|disease(s)?|medicines?|clinically proven)\b", re.I
)
ABSOLUTE_RE = re.compile(r"(?<!\d)100\s?%|\bguarantee(d)?\b|\bpermanent(ly)?\b|\binstant results?\b|\bmiracle\b", re.I)


def claim_texts(c: CheckInput) -> list[str]:
    return list(c.ex.claims) + list(c.ex.other_text)


def is_approved(text: str, approved: list[str]) -> bool:
    return any(norm(text) == norm(a) or similarity(text, a) >= 0.9 for a in approved)


@rule
def banned_words(c: CheckInput) -> list[Issue]:
    approved = list(c.product.approved_claims) if c.product else []
    issues = []
    for text in claim_texts(c):
        if is_approved(text, approved):
            continue  # rule 3.2: allowed if it is itself an approved claim
        medical = sorted({m.group(0).lower() for m in MEDICAL_RE.finditer(text)})
        if medical:
            issues.append(
                Issue(
                    "3.2",
                    "MEDICAL_CLAIM",
                    f"Claim '{text}' uses the banned word{'s' if len(medical) > 1 else ''} "
                    + " and ".join(f"'{w}'" for w in medical),
                    "FRONT",
                )
            )
        absolute = sorted({m.group(0).lower() for m in ABSOLUTE_RE.finditer(text)})
        if absolute:
            issues.append(
                Issue(
                    "3.3",
                    "ABSOLUTE_CLAIM",
                    f"Claim '{text}' uses the banned word{'s' if len(absolute) > 1 else ''} "
                    + " and ".join(f"'{w}'" for w in absolute),
                    "FRONT",
                )
            )
    return issues


@rule
def approved_claims(c: CheckInput) -> list[Issue]:
    """Rule 3.1. Exact or near-exact matches pass. For anything else, the AI is asked whether it
    means the same as an approved claim. Claims with banned words are never sent to the AI."""
    if c.product is None:
        return []
    approved = list(c.product.approved_claims)
    unapproved, reworded = [], []
    for claim in c.ex.claims:
        if is_approved(claim, approved):
            continue
        banned = MEDICAL_RE.search(claim) or ABSOLUTE_RE.search(claim)
        if c.claim_checker is not None and not banned:
            try:
                answer = c.claim_checker.same_meaning(claim, approved)
            except Exception:  # the AI is optional here; fall back to flagging it
                answer = None
            if answer is not None and answer.same_meaning:
                reworded.append(
                    Issue(
                        "3.1",
                        "CLAIM_REWORDED",
                        f"Claim '{claim}' is not word for word approved; judged to mean "
                        f"'{answer.matches}' ({answer.reason}). Please confirm.",
                        "FRONT",
                        WARNING,
                    )
                )
                continue
        unapproved.append(claim)
    issues = reworded
    if unapproved:
        quoted = " and ".join(f"'{u}'" for u in unapproved)
        issues.append(
            Issue(
                "3.1",
                "UNAPPROVED_CLAIM",
                f"Claim{'s' if len(unapproved) > 1 else ''} {quoted} "
                f"{'are' if len(unapproved) > 1 else 'is'} not in the approved claims for {c.product.code}",
                "FRONT",
            )
        )
    return issues


# ---------------------------------------------------------------- entry points
def match_product(ex: Extraction, products: Sequence[ProductLike]) -> ProductLike | None:
    """Find the product by its name on the pack. Closest match, so a typo still finds the product."""
    if ex.product_name is None or not products:
        return None
    printed = without_brand(ex.product_name.text)
    best = max(products, key=lambda p: similarity(printed, p.name))
    return best if similarity(printed, best.name) >= 0.75 else None


def run_rules(
    ex: Extraction,
    products: Sequence[ProductLike],
    claim_checker: ClaimChecker | None = None,
    product: ProductLike | None = None,
) -> tuple[ProductLike | None, list[Issue]]:
    """Returns (matched product, list of issues). Every rule runs even if another fails."""
    product = product or match_product(ex, products)
    data = CheckInput(ex=ex, product=product, claim_checker=claim_checker)
    issues: list[Issue] = []
    for fn in RULES:
        issues.extend(fn(data))
    return product, issues
