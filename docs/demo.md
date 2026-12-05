# A complete private practice case

Start in the repository with the toolkit installed. All documents in `examples/first-return` are fictional. To practice the conversation, provide only the PDFs and the taxpayer's stated facts. Ask the agent “Help me with my Canadian personal taxes.” Keep the fixture answers aside until it has checked the records.

For a reproducible CLI walkthrough, run:

```
python tools/demo.py --case "/path/outside/git/tax-practice"
```

Use a fresh empty destination. The script opens a case for 2024 and 2025, copies fictional records, resolves each year's BC resources, reconciles the original and amendment, builds worksheets, prepares entry sheets and exports the review report. It stops before software observations. The report is expected to contain pending review checks. Inspect the two years' effective slips, tax lines, entry sheets and reports. The expected 2025 employment income is 42,000 CAD, with 5,000 CAD withheld, from one effective T4.

Continue using [the software workflow](genutax.md). Collect independent observations from the reopened software and record the first-pass review in years/YYYY/review-checks.json. For each of `identity_and_address`, `elections`, `residence`, `slips_and_other_income`, `credits_and_withholding`, `carryforwards`, and `software_preview`, enter an object with status and a private evidence reference. Only mark checks verified after actually checking. Include disputed amounts and open issues in the review packet.
