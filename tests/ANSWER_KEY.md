# Answer key (made by hand, before writing the checker)

I checked all 13 artworks by eye against `data/rules.md` and `data/product_master.csv`.
The checker is tested against `expected_check_results.csv` (A01 to A12) and `expected_extra.csv` (A02_v2).

## Summary
| Artwork | Product | Result |
|---|---|---|
| A01 | P1 Red Vine Face Serum | Clean |
| A02 | P2 Rosemary Hair Growth Oil | MRP 499, should be 449 |
| A02_v2 | P2 Rosemary Hair Growth Oil | Clean (MRP fixed to 449) |
| A03 | P3 10% Niacinamide Face Serum | Net quantity missing everywhere |
| A04 | P7 Rosemary Anti Hair Fall Shampoo | Two extra claims: "Cures..." (medical) and "100% guaranteed..." (absolute) |
| A05 | P8 Vitamin C Day Cream | Ascorbyl Glucoside missing from ingredients |
| A06 | P4 Matte Sunscreen SPF 50 | Batch No. and expiry missing |
| A07 | P3 10% Niacinamide Face Serum | Three spelling errors: product name, ingredient, heading |
| A08 | P6 Hyaluronic Moisturiser | Clean |
| A09 | P2 Rosemary Hair Growth Oil | Net quantity in g instead of ml |
| A10 | P5 Korean Rice Face Wash | Manufacturer, licence no. and customer care missing |
| A11 | P1 Red Vine Face Serum | MRP printed tiny, "Inclusive of all taxes" missing |
| A12 | P8 Vitamin C Day Cream | Clean |

17 problems in 9 artworks; 3 of A01-A12 are clean.

## Choices I made
- One row per problem, not one row per rule. Where one problem breaks two rules (A07's product name breaks 1.1 and 2.2), the detail names both rules.
- A04: the two bad claims get one row each for the banned word (3.2, 3.3) and one shared row for "not an approved claim" (3.1).
- The rule is shown at the start of every detail as `[Rule x.y]`, because the required CSV has only three columns.

## Not counted as errors (shown as warnings in the app)
- Every artwork, including the clean ones, uses the same directions: "Apply 2-3 drops on clean skin or scalp". That doesn't fit a cream, shampoo, sunscreen or face wash. No numbered rule covers it, so it is a warning for the reviewer, not an error.
- "PA++++, broad spectrum" (A06) and "72-hour hydration" (A08) are the variant lines from the product master, not claims.

## Things the checker has to cope with (learned from this key)
- A07's product name is misspelled, so the product must be found by closest match, not exact match.
- MRP is written "MRP Rs 449.00" but the master says 449, so prices are compared as numbers.
- A11's MRP is present and correct, but too small. Only text size catches it, so the extraction has to report relative text size.
- A10 has a "Marketed by" address with a PIN code. That must not count as the manufacturer address.
