
from pathlib import Path
import argparse

from sad3000_core import process_invoice_batch


def main():
    parser = argparse.ArgumentParser(description="SAD 3000 desktop/server batch runner")
    parser.add_argument("--main", required=True, help="Folder containing main invoice PDFs")
    parser.add_argument("--source", required=True, help="Folder containing Mawani/DPW source PDFs")
    parser.add_argument("--output", required=True, help="Output folder")
    parser.add_argument("--copy-main", action="store_true", help="Copy main invoice instead of moving it")
    args = parser.parse_args()

    reports = process_invoice_batch(
        main_root=Path(args.main),
        source_root=Path(args.source),
        output_root=Path(args.output),
        move_main_invoice=not args.copy_main,
    )

    ok = sum(1 for r in reports if r.status == "OK")
    warn = sum(1 for r in reports if r.status == "WARNING")
    err = sum(1 for r in reports if r.status not in ("OK", "WARNING"))
    print(f"Done. OK={ok}, Warnings={warn}, Errors={err}")
    print(f"Report saved to: {Path(args.output) / 'sad3000_report.csv'}")


if __name__ == "__main__":
    main()
