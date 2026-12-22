"""Clean the Fanatics (Merchandise) export.

This source is order-line-item-level, not person-level -- one row per item
in an order, so the same customer (Client_ID) repeats across many rows.
Reads Raw_Data -> writes data/interim/fanatics_people.csv and
data/interim/fanatics_organizations.csv. Prints a summary that belongs in
docs/cleaning_log.md.
"""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from common.cleaning_utils import blank_to_null, is_missing  # noqa: E402

RAW_PATH = Path(__file__).parent.parent / "Raw_Data" / "SAMPLE - Fanatics (Merchandise) - Sheet1.csv"
INTERIM_DIR = Path(__file__).parent.parent / "data" / "interim"

KEEP_COLUMNS = [
    "Order_ID",
    "Client_ID",
    "Client_First_Name",
    "Client_Last_Name",
    "Client_Email",
    "ShipAddressTel",
    "ShipAddress0",
    "ShipAddress1",
    "ShipAddressCity",
    "ShipAddressState",
    "ShipAddressCountry",
    "ShipAddressZip",
    "Order Date",
]


def looks_like_organization(row: pd.Series) -> bool:
    """First name blank + last name reads like a group name, not a person."""
    if not pd.isna(row["Client_First_Name"]):
        return False
    last = row["Client_Last_Name"]
    if pd.isna(last):
        return False
    org_markers = ("pack ", "troop ", "company", "association", "club", "office", "team", "athletics")
    return any(marker in last.lower() for marker in org_markers)


def main():
    df = pd.read_csv(RAW_PATH, dtype=str)
    rows_in = len(df)

    df = df[KEEP_COLUMNS].copy()
    for col in KEEP_COLUMNS:
        df[col] = blank_to_null(df[col])

    before_dedup = len(df)
    df = df.drop_duplicates()
    exact_dupes_dropped = before_dedup - len(df)

    no_key_mask = (
        is_missing(df["Client_Email"])
        & is_missing(df["ShipAddressTel"])
        & is_missing(df["Client_First_Name"])
        & is_missing(df["Client_Last_Name"])
    )
    no_key_dropped = int(no_key_mask.sum())
    df = df[~no_key_mask].copy()

    org_mask = df.apply(looks_like_organization, axis=1)
    organizations = df[org_mask].copy()
    df = df[~org_mask].copy()

    # This source is one row per order LINE ITEM, not per customer -- the
    # same Client_ID repeats across every item in every order they've placed.
    # Collapse to one row per customer, keeping the row from their MOST
    # RECENT order (not just the first one), since shipping address/phone on
    # a more recent order is more likely to still be current.
    before_collapse = len(df)
    df["_order_date_parsed"] = pd.to_datetime(df["Order Date"], errors="coerce")
    df = df.sort_values("_order_date_parsed", ascending=False)
    df = df.drop_duplicates(subset=["Client_ID"], keep="first")
    df = df.drop(columns=["_order_date_parsed"])
    line_items_collapsed = before_collapse - len(df)

    INTERIM_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(INTERIM_DIR / "fanatics_people.csv", index=False)
    organizations.to_csv(INTERIM_DIR / "fanatics_organizations.csv", index=False)

    print("=== clean_fanatics.py summary ===")
    print(f"rows in (order line items):        {rows_in}")
    print(f"exact full-row dupes dropped:       {exact_dupes_dropped}")
    print(f"no-key rows dropped:                {no_key_dropped}")
    print(f"organizations routed out:           {len(organizations)}")
    print(f"extra line-items collapsed:         {line_items_collapsed}")
    print(f"customer rows written (1/Client_ID): {len(df)}")


if __name__ == "__main__":
    main()
