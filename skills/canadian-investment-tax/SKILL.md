---
name: canadian-investment-tax
description: Reconcile securities, crypto, derivatives and transfers in CAD, prepare cost-base pools and screen realized losses.
---

# Canadian Investment Tax

Before importing, identify account owner, beneficial ownership, account type, declared trading purpose, time zones, currencies, opening positions and each export's actual coverage. Request only the missing period or field. Read [the investment workflow](../../docs/investments.md). Keep TFSA and other registered activity identifiable for registration and replacement-property analysis.

Use `invest import`, `convert-cad`, `match-transfers`, `calculate-capital`, `screen-losses`, `summarize-trading` and `summarize` through the invest command group. Review quantities, proceeds and fees at full precision before converting at the applicable reporting step. An exchange receipt can represent one leg of a trade already present in another export.

For perpetuals separate settled P&L, funding, fees, collateral transfers and unrealized changes. For vaults, token wrappers, rewards and liquidations identify assets and rights exchanged from contracts or receipts. Record competing interpretations and the facts supporting each. A taxpayer's use of a wallet interface does not identify the counterparty or establish tax treatment. Check identical properties across accounts and potentially affiliated holders before finalizing a loss. Preserve tiny amounts in the ledger and explain software rounding. Never invent an acquisition date to pass a software field.
