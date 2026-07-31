# Tamil Nadu Transport Department Budget Dataset (Demand No. 48)

A structured, year-by-year dataset built from Tamil Nadu's published
"Detailed Demand for Grants" budget documents for the Transport Department,
covering financial years **2015-16 through 2026-27** (12 fiscal years, one
source PDF per year — this dataset has no missing years).

## What's in here

```
input/                  Source PDFs, as published by the Government of Tamil Nadu
output/<year>/           One folder per financial year (e.g. output/2023-2024/)
output/budget.db         SQLite database covering all 12 years
```

Each `output/<year>/` folder contains:

| File | Contents |
|---|---|
| `metadata.json` | Demand number, department, financial year, and the four top-line totals (Revenue/Capital/Loan/Grand) as printed on the document's cover page |
| `budget_facts.csv` | **The primary per-document dataset.** One row per Detailed Head budget line, as printed in *this year's own* source document, with all four year-columns and the page number it came from |
| `major_head_totals.json` | Each Major Head's 4 printed year-column totals from this document's own page-1 summary — reference data used to validate other years' Estimate/Revised/Accounts, not meant to be read on its own |
| `Budget Estimate.json` / `Budget Revised.json` / `Budget Actuals.json` | This fiscal year's Budget Estimate / Revised Estimate / actual expenditure (Accounts), nested Demand → Major → Sub Major → Minor → Scheme → Detailed Head → amount |
| `fiscal_year_validation.json` | Per major head, per kind (estimate/revised/accounts): printed total vs. calculated total from whichever document actually supplied that figure, and the difference |
| `Budget.xlsx` | One workbook: Metadata, Budget Facts, Validation (this document's own current-year reconciliation), plus whichever of Estimate/Revised/Accounts exist for this year and Fiscal Year Validation |

The two most recent years are incomplete simply because no later document
exists yet to source from — see Limitations.

### Estimate/Revised/Accounts sourcing rule

A fiscal year's Revised Estimate and Accounts (actual) figures are only
published *retrospectively*, in later years' documents. For most fiscal
years Y:

- `Budget Estimate.json` and `Budget Revised.json` are both built from document **Y+1**'s
  `budget_estimate_py` and `revised_estimate_py` columns respectively (the
  same later document reports both, together, as its own prior-year columns).
- `Budget Actuals.json` is built from document **Y+2**'s `accounts_amount` column.

**RBE exception:** 2016-17 and 2021-22 were both published as mid-year
"Revised Budget Estimate" (RBE) editions (confirmed — their filenames
identify them as such). In an RBE edition the last two printed columns both
describe the RBE's own fiscal year, so the year immediately before each
(2015-16 and 2020-21) can't use the standard rule: `Budget Estimate.json`
for those two years falls back to their own document's current-year column
instead, and `Budget Revised.json` still comes from the following RBE
document but from its 2nd column (`budget_estimate_py`) rather than the 3rd.

### `output/budget.db` (SQLite)

Built by `src/consolidate.py` + `src/build_sql_db.py` from the per-year
files above (not from the PDFs directly):

| Table | Contents |
|---|---|
| `metadata` | One row per financial year — the same fields as each `metadata.json` |
| `budget_facts` | Every `budget_facts.csv` row from every year, with a `financial_year` column added |
| `fiscal_year_summary` | Every `Budget Estimate.json`/`Budget Revised.json`/`Budget Actuals.json` tree, flattened to rows with a `kind` column (`estimate`/`revised`/`accounts`) |
| `fiscal_year_validation` | Every `fiscal_year_validation.json`, across all years — per major head, per kind: printed vs. calculated vs. difference vs. status |

All amounts are in **Rupees, Thousands**, as printed in the source
documents.

## Limitations

**The two most recent years are incomplete**, simply because no later
document exists yet to source from: **2025-26** has only `Budget
Estimate.json` and `Budget Revised.json` (no 2027-28 document exists yet
to supply Accounts), and **2026-27** has only `Budget Estimate.json`.
Nothing is guessed to fill these in.

**Extraction bugs found and fixed (2026-07-25).** Three defects in the
shared parsing code were found and fixed while building this dataset: (1) a
page-footer row (the bare printed page number) was sometimes read as an
unrecognized amount-bearing row, spuriously resetting the Detailed-Head/
Object-Head indentation baseline and double-counting the next page's first
row into its parent's total; (2) ghost Tamil-script fragments from a
bold-overlay rendering quirk in the repeated page banner occasionally
landed in the value-column band and were mistaken for real amounts, with
the same double-counting effect — including one stray glyph that survived
the first pass of that fix because it decoded as a Unicode digit-like
character rather than a real digit; (3) the page-1 summary table's
Voted-row totals were read from a single visual row, but the 2019-20
edition prints one of the four figures a few points below the rest — past
the row-grouping tolerance — so the Loan figure was dropped and the next
(unrelated) Charged row's totals were read in its place, producing
nonsensical `metadata.json` totals (`3` for Revenue/Grand Total). All three
are fixed; every year has been re-parsed and re-consolidated. Rows affected
by (1)/(2) were concentrated in 2018-19, 2019-20, and 2020-21 (Major Head
2070 in particular); other years were unaffected by that pair.

**Four more extraction bugs found and fixed (2026-07-31).** Found in
sibling departments sharing this same parsing code, then backported here:
(4) the repeated page banner's demand-number cell sometimes prints a short
duplicate pure-digit fragment landing in the *label* column's x-range; a
bare digit-only "row start" wrongly satisfied the old "starts a new
Detailed Head" check, corrupting the indentation baseline and causing a
*demoted* (dropped, not duplicated) Detailed Head aggregate; (5) a Minor
Head's very first Detailed Head, appearing right after a fresh scheme_type
declaration, could be misidentified as a second Minor Head header (both
conditions look identical via `scheme_baseline_x is None` alone) —
corrupting tracked state and double-counting the following Object Head,
fixed by also requiring `scheme_type is None`; (6) the repeated page
banner's connecting hyphen sometimes renders as its own isolated fragment
landing in the *value* column; since a bare "-" also legitimately means
"nil" in real cells, it couldn't be filtered as noise outright, so it was
misread as "a row with real amounts," resetting the baseline and
double-counting a page-final aggregate's already-counted child; (7) a bare
Charged/Voted aggregate row with a "00"-suffixed object code has no real
label position to seed the indentation baseline with, so its Object Head
children (printed afterward as ordinary rows, e.g. 30101-30108 under 30100)
established their own baseline and got double-counted as if independent
Detailed Heads — fixed by tracking the aggregate's object-code prefix
explicitly. All four are fixed; every year has been re-parsed and
re-consolidated. Of the four, only (7) actually fired on this department's
PDFs: object code `3055 00 800 AH 35100` ("Compensation Charged", a "00"
aggregate) had its child `35152` double-counted in both the 2019-20 and
2020-21 documents; both are now correctly merged into the single aggregate
row. That child's current-year amount was 0 in both years, so the fix
changed the total `budget_facts` row count (930 → 928 across the dataset)
without moving any validated total — the PASS/FAIL counts below are
unchanged from before this backport. Bugs (4), (5), and (6) depend on PDF
rendering quirks that did not occur anywhere in this department's 12 source
documents, so they had no effect here; they're backported anyway since the
underlying defect is in the shared parsing code and could affect a future
edition.

**Validation status.** Own-document Major Head checks: 178/180 (99.4%) —
the 2 misses are a harmless validator artifact, not a data error: Major
Head 2217 in 2016-17 and Major Head 3075 in 2025-26 each have a real
Detailed Head line whose current-year figure is genuinely printed as zero
(offset by an equal-and-opposite Deduct-Recoveries/Inter-Account-Transfer
line), so nothing appears on that document's own page-1 summary table for
that major head — the validator has no printed total to compare against
and always flags that as FAIL regardless of the (correct, zero) calculated
value. Cross-year Estimate/Revised/Accounts checks: 477/485 (98.4%) — of
the 8 misses, 5 are the same zero/zero artifact propagating across the
years that source from those two documents, and the remaining 3 (all in
2022-23's Accounts, sourced from 2024-25) are ±1 to ±2 rupees-thousand,
visible rounding in the source document's own printed figures relative to
the sum of its own Major Head lines, not an extraction defect.

## License

The structured dataset (everything in `output/`) is released under
**CC0 1.0** — no rights reserved, use it for anything. See
[LICENSE](LICENSE). The source PDFs in `input/` remain the property of the
Government of Tamil Nadu; they're included here because they're public
records.

## Scope

This dataset covers Demand No. 48 (Transport Department) only — Tamil
Nadu's state budget has ~40 other demands for other departments, not
included here. It captures the budget/accounting hierarchy (which
directorate spends how much, on what, under which scheme) at the Detailed
Head level — the finer "Object Head" breakdown beneath it is already summed
into that figure by the source document itself.
