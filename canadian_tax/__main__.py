import argparse
import json
import sys
from .storage import case_lock


def main(argv=None):
    from . import (
        case,
        resources,
        inventory,
        worksheets,
        import_transactions,
        entry_sheet,
        review,
    )

    p = argparse.ArgumentParser(
        prog="canadian-tax",
        description="Prepare and review private Canadian tax workpapers.",
    )
    subs = p.add_subparsers(required=True)
    for module in (
        case,
        resources,
        inventory,
        worksheets,
        import_transactions,
        entry_sheet,
        review,
    ):
        module.register(subs)
    args = p.parse_args(argv)
    try:
        with case_lock(args.case):
            result = args.run(args)
        if result is not None:
            print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
        return 0
    except (ValueError, OSError, ArithmeticError) as exc:
        print(f"Cannot complete command: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
