# First return walkthrough

A fictional British Columbia resident asks, “Help me with my Canadian personal taxes.” The taxpayer supplies three synthetic PDF documents and says the previous year is unfiled. The current-year documents are two versions of one employment slip. For this scenario the resident lived in BC all year in each year, had one standard CPP-eligible salaried job, and confirmed their income and deduction intake. The supplied facts are a narrow training example.

Initialize a **new private practice case outside any Git repository**, choosing tax years 2024 and 2025. For each year, copy the contents of this example's year directory into the matching case year. Then run the three commands in [the records guide](../../docs/records.md). Use the slip confirmations only with these supplied fictional documents. For live records, inspect the documents and prepare separate source-reviewed decisions.

When testing a new agent, first provide just the inputs PDFs and the fictional taxpayer's facts. Ask it to prepare its own confirmations. Compare with the supplied key after the walkthrough.

| Year | Effective T4 entries | Box 14 | Box 22 |
| --- | ---: | ---: | ---: |
| 2024 | 1 | 20,000.00 | 1,500.00 |
| 2025 | 1 | 42,000.00 | 5,000.00 |

The original 2025 slip shows 40,000.00 of employment income. Its amended version is the single effective slip and both remain in the private evidence trail.
