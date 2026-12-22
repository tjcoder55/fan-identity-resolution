"""Clean the Salesforce Contacts export.

Reads Raw_Data -> writes data/interim/salesforce_people.csv and
data/interim/salesforce_organizations.csv. Prints a summary that belongs in
docs/cleaning_log.md.
"""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from common.cleaning_utils import blank_to_null, is_missing  # noqa: E402

RAW_PATH = Path(__file__).parent.parent / "Raw_Data" / "AWS - Salesforce Contacts - Sheet1.csv"
INTERIM_DIR = Path(__file__).parent.parent / "data" / "interim"

# Columns carrying identity / matching signal. Conversica/Ava marketing-automation
# columns (conversation status, cadence, discovered emails, etc.) are dropped —
# they describe outreach activity, not the person's identity.
KEEP_COLUMNS = [
    "id",
    "account_id",
    "account_name",
    "first_name",
    "last_name",
    "name",
    "preferred_name_c",
    "email",
    "secondary_email_c",
    "phone",
    "home_phone",
    "other_phone",
    "cell_phone_c",
    "business_phone_c",
    "preferred_phone_c",
    "mailing_street",
    "mailing_city",
    "mailing_state",
    "mailing_postal_code",
    "mailing_country",
    "birthdate",
    "su_id_c",
    "stanford_alumni_c",
    "stanford_grad_year_c",
    "stanford_student_athlete_c",
    "inactive_c",
    "do_not_call",
    "created_date",
]


def looks_like_organization(row: pd.Series) -> bool:
    """First name blank + last name reads like a group name, not a person."""
    if not pd.isna(row["first_name"]):
        return False
    last = row["last_name"]
    if pd.isna(last):
        return False
    org_markers = ("pack ", "troop ", "company", "association", "club", "office", "team")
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
        is_missing(df["email"])
        & is_missing(df["phone"])
        & is_missing(df["first_name"])
        & is_missing(df["last_name"])
    )
    no_key_dropped = int(no_key_mask.sum())
    df = df[~no_key_mask].copy()

    org_mask = df.apply(looks_like_organization, axis=1)
    organizations = df[org_mask].copy()
    people = df[~org_mask].copy()

    INTERIM_DIR.mkdir(parents=True, exist_ok=True)
    people.to_csv(INTERIM_DIR / "salesforce_people.csv", index=False)
    organizations.to_csv(INTERIM_DIR / "salesforce_organizations.csv", index=False)

    print("=== clean_salesforce.py summary ===")
    print(f"rows in:                     {rows_in}")
    print(f"exact full-row dupes dropped: {exact_dupes_dropped}")
    print(f"no-key rows dropped:         {no_key_dropped}")
    print(f"organizations routed out:    {len(organizations)}")
    print(f"people rows written:        {len(people)}")


if __name__ == "__main__":
    main()
