# Synthetic returns tested in GenuTax

On December 5, 2026, a Codex agent exercised the BC employee practice case in a private temporary directory using GenuTax Standard for Windows, build 1.92.9605.26107. The operator had authored the fictional slips and knew the scenario. This was a separate execution from the worksheet implementation, with that limitation on evaluator independence.

## Public CLI

The operator followed the front-door and records instructions and ran the documented two-year demo on a fresh case. The 2024 inputs produced one effective T4. The 2025 original and amendment also produced one effective T4, with employment income of $42,000.00 and withholding of $5,000.00. Both years had empty record and worksheet issue lists. Both review reports correctly required software observations. The 2024 worksheet calculated a $2,857.76 refund and the 2025 worksheet calculated $573.95.

### Starting with just the source PDFs

In a separate 2025 run the operator supplied the PDFs and intake facts without their fixture answer manifest, plus a renamed second copy of the amendment. Indexing reported three files and two unique documents. Extraction proposed two pages. Before confirmation, reconciliation produced zero verified slips and two review items. The operator inspected both rendered pages, assigned a common employment key and separate revisions, verified the amounts and recorded the province directly from box 10. Reconciliation then produced one effective slip and zero record issues. The independently confirmed lines 10100, 43700 and 48400 were $42,000.00, $5,000.00 and $573.95.

## 2024 Windows comparison

The operator created a separate fictional taxpayer file, entered the 2024 T4 through the interview, and read these amounts from the employment summary.

| T1 line | GenuTax | Worksheet |
| --- | ---: | ---: |
| 10100 Employment income | $20,000.00 | $20,000.00 |
| 22215 Enhanced CPP deduction | $165.00 | $165.00 |
| 30800 Base CPP contributions | $816.75 | $816.75 |
| 31200 EI premiums | $332.00 | $332.00 |
| 31260 Canada employment amount | $1,433.00 | $1,433.00 |
| 43700 Income tax deducted | $1,500.00 | $1,500.00 |

After completing the workers benefit interview, the operator saved and closed the taxpayer file, confirmed the blank GenuTax workspace, reopened the file and explicitly selected the existing 2024 return. The reopened interview showed $20,000.00 total income, $19,835.00 net and taxable income, $1,590.00 on line 45300, and a $2,857.76 refund. All four observations matched the worksheet. The earlier $1,267.76 running refund excluded the workers benefit until the eligibility questions and claim had been entered.

The interview can skip the employment section when its topic checkbox remains clear. Confirm the checkmark after selecting a topic and compare the slip summary to the effective evidence. The slip editor opens a separate native window. This test used a local Windows adapter scoped to the isolated test process and its visible slip dialog. It did not transmit a return, create an online account, or use a real taxpayer identifier.

## 2025 Windows comparison

The operator used File → New → Tax Return in the same synthetic household, selected 2025 and observed GenuTax's prior-year carryforward message. The interview displayed a $3,600.00 RRSP deduction limit. That is a software projection in this fictional case. An actual taxpayer should use their assessment or CRA account. The carried-forward employment topic was selected, while the 2025 T4 summary initially had no entries.

The operator entered the amended T4 once and read the values in the editor. Box 10 was BC, boxes 14, 24 and 26 each showed $42,000.00, box 16 showed $2,290.75, box 18 showed $688.80 and box 22 showed $5,000.00. The superseded original stayed out of the interview.

After saving and closing the file, the operator observed the blank application, reopened the same household, saw both 2025 and 2024 listed as existing returns, and selected 2025. The reopened T4 summary showed one employer and $42,000.00 employment income. The sidebar showed $42,000.00 total income, $41,615.00 net income, $41,615.00 taxable income, $5,000.00 refundable credits and a $573.95 refund. Those observed amounts agreed with the CLI. This was a saved-draft comparison at the T4 summary screen. The operator did not perform a full review of every return line or a filing-readiness certification.
