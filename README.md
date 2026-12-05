# Canadian Tax Skills

## A message from Muta

I built these skills from what my agent learned while helping me prepare my own Canadian personal taxes. With supervision, today’s AI agents can do much of the legwork, from organizing slips to tracing where a number on a return came from. I’m sharing what we learned to give your agent a head start.

**Use these skills at your own risk.** Before you file, review everything your agent produces. Check the numbers against your records and make sure you understand each claim. If your return is complex, have a qualified Canadian tax professional review it. If you don’t understand Canadian personal taxes well enough to spot a mistake, work with a professional from the start.

My recommendation is Codex Astra or Claude Opus, with reasoning effort set to high.

**My tax software pick for Windows is GenuTax Standard.** It’s free for personal use, and we tested the workflow by saving and reopening two fictional returns in it. If you live in Québec, it handles the federal T1 only. You’ll need software authorized by Revenu Québec for the provincial TP-1. [Get GenuTax Standard](https://www.genutax.ca/) · [Check CRA’s supported years and limitations](https://www.canada.ca/en/services/taxes/income-tax/personal-income-tax/how-file/tax-software/find-software/genutax-details.html)

## Start here

**Help me with my Canadian personal taxes.** Give that sentence to an agent that has loaded [the front-door skill](skills/canadian-personal-taxes/SKILL.md). The taxpayer can choose their language, years and software during the conversation.

This public beta combines seven portable agent skills with a Python workpaper toolkit. Its scope is Canadian personal returns. Resource routing, tested arithmetic and completed software entry are distinct capabilities. See [coverage](docs/tax-coverage.md) and [software compatibility](docs/genutax.md).

For someone filing in 2026, select the actual tax year on their slip or notice. The 2022–2025 packages cover all provinces and territories in English and French, including a separate Québec TP-1 workflow. For income earned in 2026, the toolkit keeps calculations provisional pending final forms.

## Get started

1. Clone this repository into a clean tools directory. A taxpayer's slips, statements and working return belong in a separate local case directory. Anyone with access to the repository should only see fictional examples.
2. On Python 3.11 or newer install with `python -m pip install -e .`. For PDF review packets use `python -m pip install -e ".[pdf]"`. Use `python -m canadian_tax --help` to discover commands.
3. Follow [START-HERE](START-HERE.md) for Codex or any agent that can read Markdown. A reader without Python can use the procedures and the [manual worksheet](docs/manual-entry.csv).
4. To try the synthetic household, see [the demonstration](docs/demo.md). Run the test suite with `python -m unittest discover -s tests -v`.

## What you get

| Need | Skill |
| --- | --- |
| Start, catch up, resume | [Canadian personal taxes](skills/canadian-personal-taxes/SKILL.md) |
| Find the correct year and jurisdiction | [Tax resources](skills/canadian-tax-resources/SKILL.md) |
| Reconcile originals and amendments | [Records](skills/canadian-tax-records/SKILL.md) |
| Prepare annual figures and carryforwards | [T1 preparation](skills/canadian-t1-preparation/SKILL.md) |
| Trace investment activity | [Investments](skills/canadian-investment-tax/SKILL.md) |
| Enter and reopen a draft | [Software entry](skills/canadian-tax-software-entry/SKILL.md) |
| Understand the result | [Return review](skills/canadian-tax-return-review/SKILL.md) |

A signed-in account is optional. Local source files and manually verified evidence can support preparation. Only grant an agent access to sources you choose. Check the privacy settings of any agent or cloud service you use before providing tax records. The CLI works on local files; resource verification can contact public authorities. Software entry uses the user's chosen computer controls. No command signs or submits a return.

## Maintenance

Keep a source's printed year with each rule and fixture. When the publisher changes the form or a software version changes the interview, update the dated reference, obtain an independently calculated fictional expectation, and rerun the scenario before extending the compatibility table. Do not commit downloads from a live taxpayer session.

See the [validation evidence](docs/validation.md) for the tests behind this release.
