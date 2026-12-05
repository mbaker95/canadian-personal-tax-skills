# Validation evidence

## Reproduce the checks

Run `python -m unittest discover -s tests -v`, then follow [the two-year practice case](demo.md). The [public CI history](https://github.com/mbaker95/canadian-personal-tax-skills/actions/workflows/test.yml) records Windows and Ubuntu runs on Python 3.11 and 3.13, including the installer and PDF export.

## Scope observed on December 5, 2026

| Check | Evidence |
| --- | --- |
| Dated national package routing | All 104 CRA package pages for 2022–2025 returned official HTML with the requested year in the page title or heading. The catalog covers 13 jurisdictions in English and French. The 2026 tax year has separate planning status. |
| Annual arithmetic | Two fictional BC employment returns exercise amendments, withholding, CPP, credits and refund calculations. The [adult national baseline](national-baseline.md) covers one 2025 fact pattern in each jurisdiction using independently checked form inputs. The [annual coverage table](tax-coverage.md) describes which calculations need additional workpapers. |
| Investments and records | Synthetic fixtures exercise document identity, slip amendments, duplicate trades, transfers, currency conversion, loss review and unresolved evidence. Run the named tests to inspect exact coverage. |
| Software comparison | The local workflow checks independently collected observations, missing or duplicate entries, source changes, separate Quebec totals and open issues. An empty observation set leaves the review pending. |
| Second agent | OpenCode 1.18.12 ran a file-only trial in a separate fictional workspace. It read the Markdown workflow, extracted all three T4 PDFs, identified the amended slip, reconciled one effective slip per year, ran the review and recorded the pending worksheets and software checks. |
| Windows interview | The [live GenuTax comparison](forward-test-records.md) records the software build, fields the operator inspected, and results after reopening the saved practice file. |

All demonstration amounts and returns in this repository belong to fictional cases. A passing software comparison requires observations from the specific reopened taxpayer file and year.
