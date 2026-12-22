"""Run clean -> standardize for all 6 sources and print a summary table."""

import subprocess
import sys
from pathlib import Path

import pandas as pd

SCRIPTS_DIR = Path(__file__).parent
PROCESSED_DIR = SCRIPTS_DIR.parent / "data" / "processed"
RAW_DIR = SCRIPTS_DIR.parent / "Raw_Data"

RAW_COUNTS = {
    "salesforce": "AWS - Salesforce Contacts - Sheet1.csv",
    "vivenu": "AWS - Vivenu Customers - Sheet1.csv",
    "qualtrics": "AWS - Qualtrics Survey Question Response - Sheet1.csv",
    "fanatics": "SAMPLE - Fanatics (Merchandise) - Sheet1.csv",
    "eloqua": "SAMPLE - Eloqua Customers (Email Marketing) - Sheet1.csv",
    "comcast": "SAMPLE - Comcast WiFi Captive Portal - Sheet1.csv",
}

STEPS = [
    "clean_salesforce.py",
    "clean_vivenu.py",
    "clean_qualtrics.py",
    "clean_fanatics.py",
    "clean_eloqua.py",
    "clean_comcast.py",
    "standardize.py",
]


def main():
    for step in STEPS:
        print(f"\n--- running {step} ---")
        result = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / step)], capture_output=True, text=True
        )
        print(result.stdout)
        if result.returncode != 0:
            print(result.stderr, file=sys.stderr)
            sys.exit(result.returncode)

    print("\n=== final row-count summary ===")
    print(f"{'source':<12}{'raw rows':>10}{'standardized':>15}{'organizations':>15}")
    for source, raw_file in RAW_COUNTS.items():
        raw_rows = len(pd.read_csv(RAW_DIR / raw_file, dtype=str))
        standardized = pd.read_parquet(PROCESSED_DIR / f"{source}_standardized.parquet")
        org_path = PROCESSED_DIR / f"{source}_organizations.parquet"
        org_rows = len(pd.read_parquet(org_path)) if org_path.exists() else 0
        print(f"{source:<12}{raw_rows:>10}{len(standardized):>15}{org_rows:>15}")


if __name__ == "__main__":
    main()
