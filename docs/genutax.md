# Computer-use software entry

| Workflow | Evidence and limits |
| --- | --- |
| Generic | Worksheet and observation comparison run locally for any product. A human or agent reads the live software and records the independent observations. |
| GenuTax Standard on Windows | Manual adapter for T4 slips, investment slips, deductions and year summaries. Verify the installed release and interview labels as you go. The toolkit does not drive the Windows desktop or modify GT1 internals. |
| Quebec TP-1 | Check Revenu Québec's authorized products and supported years. Verify both applicable returns and record their results separately. |

See the [Windows test observations](forward-test-records.md) for the exact GenuTax build, tax years and fields checked.

Check [CRA certified software](https://www.canada.ca/en/services/taxes/income-tax/personal-income-tax/how-file/tax-software/find-software.html), the [GenuTax publisher](https://www.genutax.ca/), and [Revenu Québec online filing](https://www.revenuquebec.ca/en/citizens/income-tax-return/filing-your-income-tax-return/filing-your-income-tax-return-online/).

1. Identify the product, version, taxpayer file and year. Open the existing taxpayer file and its existing return for the year when there is one. Confirm the application title and summary before entry. The taxpayer handles credentials and sensitive identifier entry as required by the chosen agent.
2. Visit identification, residence, marital status and provincial selections. Confirm saved field values after navigating away and back. Verify dates, spelling, preferred correspondence and the taxpayer's actual elections.
3. In each slip section, inspect existing entries first. Match issuer and supplementary boxes. Close the slip dialog and verify its summary row. For a T5008 that already feeds Schedule 3, verify the schedule without adding the disposition again.
4. For business or capital entries, use the relevant section and explicit treatment in the workpapers. Review loss balances, applied amounts and refundable credits. Record unsupported fields and software rounding. A matching refund can conceal a duplicate slip or wrong date.
5. Use Save, reopen the same file and year, and inspect the full-copy preview. The stages for preview, printing and filing are distinct. Stop at the preview or summary. Leave a discrepancy open if the software requires an unknown fact.
6. Outside GenuTax, create an observations JSON list from what the reopened software actually displays. Each row has an entry-sheet ID and a string value. Include all slip boxes, calculated totals, extra rows and duplicate occurrences. For example, a source labeled T1 line 15000 could produce `{"id":"T1/15000","value":"32000.00"}`. Store the observed year, version and reviewed section using `software checkpoint --help`. Never copy expected rows into observations to obtain a passing check.
7. Run `software verify`, `review run` and `review export`. Retain the original private draft alongside the case. Record the reason for any tax software routing exception.

Detached dialogs can take focus while the parent screen stays unchanged. Read the active dialog and current year again before attempting a second input. On a lost session, reload the saved draft, inspect the slip count and resume at the first missing field.

### Complex interview inputs

For a verified Schedule 3, T2125 or credit schedule, record each underlying input the UI requires in the private year's `software-inputs.json` as an array of objects. Give each field a stable ID and cite the originating row or document. For example, one fictional property might supply `{"id":"sale-001-proceeds","section":"Capital Gains and Losses / Crypto-Assets","field":"Proceeds of disposition","value":"125.00","evidence_ids":["trade-001"]}`. Include each required date, quantity, cost and expense from the workpapers. Run prepare-entry again. The resulting rows are marked worksheet input. Calculated T1 output rows stay in the verification section; entering them again can duplicate income. Keep any unresolved cost or date in the issue list.
