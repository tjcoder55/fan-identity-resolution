"""Clean the Comcast WiFi Captive Portal export.

This source is device-level, not person-level -- one row per device
connection event, identified by MAC Address. There is no name field at all
in this source; "Registered Email" is the only person-identifying signal
(Registered Phone exists in the schema but is 0% populated in this export).
Reads Raw_Data -> writes data/interim/comcast_devices.csv. Prints a summary
that belongs in docs/cleaning_log.md.
"""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from common.cleaning_utils import blank_to_null, is_missing  # noqa: E402

RAW_PATH = (
    Path(__file__).parent.parent
    / "Raw_Data"
    / "SAMPLE - Comcast WiFi Captive Portal - Sheet1.csv"
)
INTERIM_DIR = Path(__file__).parent.parent / "data" / "interim"

KEEP_COLUMNS = [
    "ID",
    "MAC Address",
    "Registered Email",
    "Registered Phone",
    "Device Type",
    "Device Family",
    "Site",
    "Switch Location",
    "SSID",
    "First Seen",
]


def main():
    df = pd.read_csv(RAW_PATH, dtype=str)
    rows_in = len(df)

    df = df[KEEP_COLUMNS].copy()
    for col in KEEP_COLUMNS:
        df[col] = blank_to_null(df[col])
    df["MAC Address"] = df["MAC Address"].str.upper()

    before_dedup = len(df)
    df = df.drop_duplicates()
    exact_dupes_dropped = before_dedup - len(df)

    # Registered Email is the only person-identifying field this source has
    # (no name, no populated phone) -- a row with no email is just anonymous
    # network traffic, not a fan record.
    no_key_mask = is_missing(df["Registered Email"])
    no_key_dropped = int(no_key_mask.sum())
    df = df[~no_key_mask].copy()

    INTERIM_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(INTERIM_DIR / "comcast_devices.csv", index=False)

    print("=== clean_comcast.py summary ===")
    print(f"rows in:                     {rows_in}")
    print(f"exact full-row dupes dropped: {exact_dupes_dropped}")
    print(f"no-key (no registered email) rows dropped: {no_key_dropped}")
    print(f"device rows written:        {len(df)}")


if __name__ == "__main__":
    main()
