"""Clean the Vivenu Customers export.

Reads Raw_Data -> writes data/interim/vivenu_people.csv and
data/interim/vivenu_organizations.csv. Prints a summary that belongs in
docs/cleaning_log.md.
"""

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from common.cleaning_utils import blank_to_null, is_missing  # noqa: E402

RAW_PATH = Path(__file__).parent.parent / "Raw_Data" / "AWS - Vivenu Customers - Sheet1.csv"
INTERIM_DIR = Path(__file__).parent.parent / "data" / "interim"

KEEP_COLUMNS = [
    "_id",
    "primaryemail",
    "prename",
    "lastname",
    "name",
    "phone",
    "location",
    "extrafields",
    "createdat",
    "company",
]

ORG_NAME_MARKERS = ("ticket office", "athletics", "company", "association", "club", "office", "team")


def parse_json_field(value):
    if pd.isna(value):
        return {}
    try:
        parsed = json.loads(value)
        return parsed if isinstance(parsed, dict) else {}
    except (json.JSONDecodeError, TypeError):
        return {}


def looks_like_organization(row: pd.Series) -> bool:
    name = row["name"]
    if pd.isna(name):
        return False
    return any(marker in name.lower() for marker in ORG_NAME_MARKERS)


def main():
    df = pd.read_csv(RAW_PATH, dtype=str)
    rows_in = len(df)

    df = df[KEEP_COLUMNS].copy()
    for col in KEEP_COLUMNS:
        df[col] = blank_to_null(df[col])

    before_dedup = len(df)
    df = df.drop_duplicates()
    exact_dupes_dropped = before_dedup - len(df)

    address = df["location"].apply(parse_json_field)
    df["address_street"] = blank_to_null(address.apply(lambda d: d.get("street")))
    df["address_city"] = blank_to_null(address.apply(lambda d: d.get("city")))
    df["address_state"] = blank_to_null(address.apply(lambda d: d.get("state")))
    df["address_postal"] = blank_to_null(address.apply(lambda d: d.get("postal")))
    df["address_country"] = blank_to_null(address.apply(lambda d: d.get("country")))

    extra = df["extrafields"].apply(parse_json_field)
    df["paciolan_id"] = extra.apply(lambda d: d.get("paciolan_id"))

    df = df.drop(columns=["location", "extrafields"])

    no_key_mask = (
        is_missing(df["primaryemail"])
        & is_missing(df["phone"])
        & is_missing(df["prename"])
        & is_missing(df["lastname"])
    )
    no_key_dropped = int(no_key_mask.sum())
    df = df[~no_key_mask].copy()

    org_mask = df.apply(looks_like_organization, axis=1)
    organizations = df[org_mask].copy()
    people = df[~org_mask].copy()

    INTERIM_DIR.mkdir(parents=True, exist_ok=True)
    people.to_csv(INTERIM_DIR / "vivenu_people.csv", index=False)
    organizations.to_csv(INTERIM_DIR / "vivenu_organizations.csv", index=False)

    print("=== clean_vivenu.py summary ===")
    print(f"rows in:                     {rows_in}")
    print(f"exact full-row dupes dropped: {exact_dupes_dropped}")
    print(f"no-key rows dropped:         {no_key_dropped}")
    print(f"organizations routed out:    {len(organizations)}")
    print(f"people rows written:        {len(people)}")


if __name__ == "__main__":
    main()
