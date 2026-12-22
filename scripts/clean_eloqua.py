"""Clean the Eloqua Customers (Email Marketing) export.

Reads Raw_Data -> writes data/interim/eloqua_people.csv and
data/interim/eloqua_organizations.csv. Prints a summary that belongs in
docs/cleaning_log.md.
"""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from common.cleaning_utils import blank_to_null, is_missing  # noqa: E402

RAW_PATH = (
    Path(__file__).parent.parent
    / "Raw_Data"
    / "SAMPLE - Eloqua Customers (Email Marketing) - Sheet1.csv"
)
INTERIM_DIR = Path(__file__).parent.parent / "data" / "interim"

# Job Role and Birthday are in the schema but 0% populated in this export --
# kept anyway so the pipeline doesn't break if a future load actually has them.
# SFDC Contact ID is a genuine cross-system key -- when populated, it's a
# direct reference to a Salesforce contact record, not just a fuzzy signal.
KEEP_COLUMNS = [
    "ContactID",
    "Email Address",
    "First Name",
    "Last Name",
    "Full Name",
    "Company",
    "Address 1",
    "City",
    "State or Province",
    "Zip or Postal Code",
    "Country",
    "Business Phone",
    "Mobile Phone",
    "Job Role",
    "Preferred Name",
    "Birthday",
    "Date Created",
    "SFDC Contact ID",
]

# NOTE (data quality finding): unlike Salesforce/Vivenu/Fanatics, organizational
# accounts here do NOT have a blank first name -- the org's name is itself split
# across First Name/Last Name (e.g. "Stanford Athletics" / "Ticket Office", "TCU"
# / "Tickets"). Checking the Company field instead would wrongly flag real
# people who work at a club/academy (e.g. a youth soccer club employee) as an
# organization, so this checks First/Last Name only, same as the other sources.
ORG_MARKERS = ("pack ", "troop ", "company", "association", "club", "office", "ticket", "team", "athletics")


def looks_like_organization(row: pd.Series) -> bool:
    for field in ("First Name", "Last Name"):
        value = row[field]
        if not pd.isna(value) and any(marker in value.lower() for marker in ORG_MARKERS):
            return True
    return False


def main():
    df = pd.read_csv(RAW_PATH, dtype=str)
    rows_in = len(df)

    df = df[KEEP_COLUMNS].copy()
    for col in KEEP_COLUMNS:
        df[col] = blank_to_null(df[col])

    before_dedup = len(df)
    df = df.drop_duplicates()
    exact_dupes_dropped = before_dedup - len(df)

    # Email Address is 100% populated in this export, so no row is ever fully
    # unrecoverable here -- kept as a safety net for future loads, not because
    # it filters anything today.
    no_key_mask = (
        is_missing(df["Email Address"])
        & is_missing(df["Business Phone"])
        & is_missing(df["First Name"])
        & is_missing(df["Last Name"])
    )
    no_key_dropped = int(no_key_mask.sum())
    df = df[~no_key_mask].copy()

    org_mask = df.apply(looks_like_organization, axis=1)
    organizations = df[org_mask].copy()
    people = df[~org_mask].copy()

    INTERIM_DIR.mkdir(parents=True, exist_ok=True)
    people.to_csv(INTERIM_DIR / "eloqua_people.csv", index=False)
    organizations.to_csv(INTERIM_DIR / "eloqua_organizations.csv", index=False)

    print("=== clean_eloqua.py summary ===")
    print(f"rows in:                     {rows_in}")
    print(f"exact full-row dupes dropped: {exact_dupes_dropped}")
    print(f"no-key rows dropped:         {no_key_dropped}")
    print(f"organizations routed out:    {len(organizations)}")
    print(f"people rows written:        {len(people)}")


if __name__ == "__main__":
    main()
