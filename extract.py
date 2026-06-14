#!/usr/bin/env python3
"""
Lease Abstract Extractor
Usage: python extract.py input/
"""
import sys
from pathlib import Path

SUPPORTED = {".pdf", ".xlsx", ".xls", ".csv", ".png", ".jpg", ".jpeg", ".tiff", ".tif", ".webp"}


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python extract.py <input_directory>")
        sys.exit(1)

    input_dir = Path(sys.argv[1])
    if not input_dir.exists():
        print(f"Error: '{input_dir}' does not exist.")
        sys.exit(1)

    files = sorted(
        p for p in input_dir.rglob("*")
        if p.is_file() and p.suffix.lower() in SUPPORTED
    )

    if not files:
        print(f"No supported files found in '{input_dir}'.")
        print(f"Supported: {', '.join(sorted(SUPPORTED))}")
        sys.exit(1)

    print(f"Found {len(files)} file(s) to process.\n")

    from extractor.parsers import parse_file
    from extractor.extractor import extract_lease_data
    from extractor.excel_writer import write_excel

    all_records = []

    for file_path in files:
        print(f"Processing: {file_path.name}")
        try:
            content = parse_file(file_path)
            records = extract_lease_data(content, file_path.name)
            all_records.extend(records)
            print(f"  Extracted {len(records)} record(s).")
        except Exception as exc:
            print(f"  Error: {exc}")

    if not all_records:
        print("\nNo lease records were extracted.")
        sys.exit(1)

    output_path = Path("output") / "lease_abstract.xlsx"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    write_excel(all_records, output_path)

    print(f"\nDone. {len(all_records)} total record(s) written to: {output_path}")


if __name__ == "__main__":
    main()
