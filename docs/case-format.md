# Private case contract, version 1

- `case.json` stores the schema version and an ordered list of tax years. `questions.json` stores an array of objects with year, question and status. An answer updates its own question.
- `years/YYYY/inputs/` holds provided originals. `evidence.csv`, `slips.json` and `record-issues.json` preserve source identity and unresolved slip questions. Store taxpayer-confirmed facts in `facts.json` using the precise keys documented in [worksheet coverage](tax-coverage.md).
- `lines.json` holds form, line, label, amount in CAD, governing source, evidence IDs and status. `return-issues.json` records partial or unsupported calculations. Investment schedules can span years. See [investments](investments.md) for fields and treatment decisions.
- `entry-sheet.csv` separates slip input from calculated comparisons. `checkpoint.json` records product/version, observed year, interview position and actual observations. It is updated when a new complete set of observations is captured.
- `review.json` is the verification snapshot. `review.md` and optional `review.pdf` are the taxpayer handoff; use fresh review output after any edits. Trade legs and intermediate values retain precision; monetary JSON values use decimal strings.

For manual or specialist review store the original source, the year-specific authority, the calculation, material assumptions and disposition in the private case. Include unresolved discrepancies in questions.json. A draft figure can be presented with an open item; its status and potential refund impact must accompany it.
