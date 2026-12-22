"""Map each interim 'people' file into the canonical schema and write Parquet.

Canonical schema is documented in docs/canonical_schema.md — keep the two in
sync when this changes.
"""

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from common.cleaning_utils import normalize_email, normalize_name, normalize_phone  # noqa: E402

INTERIM_DIR = Path(__file__).parent.parent / "data" / "interim"
PROCESSED_DIR = Path(__file__).parent.parent / "data" / "processed"

CANONICAL_COLUMNS = [
    "global_record_id",
    "source_system",
    "source_id",
    "email_norm",
    "email_secondary_norm",
    "phone_norm",
    "phone_secondary_norm",
    "first_name_norm",
    "last_name_norm",
    "full_name_norm",
    "address_street",
    "address_city",
    "address_state",
    "address_postal",
    "address_country",
    "birthdate",
    "deterministic_id",
    "created_at",
    "raw_source_ref",
    "device_mac_address",
]


def first_non_null(*series_list):
    result = series_list[0]
    for s in series_list[1:]:
        result = result.where(result.notna(), s)
    return result


def standardize_salesforce():
    df = pd.read_csv(INTERIM_DIR / "salesforce_people.csv", dtype=str)
    out = pd.DataFrame(index=df.index)
    out["source_system"] = "salesforce"
    out["source_id"] = df["id"]
    out["email_norm"] = normalize_email(df["email"])
    out["email_secondary_norm"] = normalize_email(df["secondary_email_c"])
    out["phone_norm"] = normalize_phone(df["phone"])
    out["phone_secondary_norm"] = normalize_phone(
        first_non_null(df["cell_phone_c"], df["home_phone"], df["other_phone"])
    )
    out["first_name_norm"] = normalize_name(df["first_name"])
    out["last_name_norm"] = normalize_name(df["last_name"])
    out["full_name_norm"] = normalize_name(
        first_non_null(df["preferred_name_c"], df["name"])
    )
    out["address_street"] = df["mailing_street"]
    out["address_city"] = df["mailing_city"]
    out["address_state"] = df["mailing_state"]
    out["address_postal"] = df["mailing_postal_code"]
    out["address_country"] = df["mailing_country"]
    out["birthdate"] = df["birthdate"]
    out["deterministic_id"] = df["su_id_c"]
    out["created_at"] = pd.to_datetime(df["created_date"], errors="coerce", utc=True)
    out["raw_source_ref"] = "salesforce_people.csv#" + df.index.astype(str)
    out["device_mac_address"] = pd.NA
    out["global_record_id"] = out["source_system"] + "_" + out["source_id"]
    return out[CANONICAL_COLUMNS]


def standardize_vivenu():
    df = pd.read_csv(INTERIM_DIR / "vivenu_people.csv", dtype=str)
    out = pd.DataFrame(index=df.index)
    out["source_system"] = "vivenu"
    out["source_id"] = df["_id"]
    out["email_norm"] = normalize_email(df["primaryemail"])
    out["email_secondary_norm"] = pd.NA
    out["phone_norm"] = normalize_phone(df["phone"])
    out["phone_secondary_norm"] = pd.NA
    out["first_name_norm"] = normalize_name(df["prename"])
    out["last_name_norm"] = normalize_name(df["lastname"])
    out["full_name_norm"] = normalize_name(df["name"])
    out["address_street"] = df["address_street"]
    out["address_city"] = df["address_city"]
    out["address_state"] = df["address_state"]
    out["address_postal"] = df["address_postal"]
    out["address_country"] = df["address_country"]
    out["birthdate"] = pd.NA
    out["deterministic_id"] = df["paciolan_id"]
    out["created_at"] = pd.to_datetime(df["createdat"], errors="coerce", utc=True)
    out["raw_source_ref"] = "vivenu_people.csv#" + df.index.astype(str)
    out["device_mac_address"] = pd.NA
    out["global_record_id"] = out["source_system"] + "_" + out["source_id"]
    return out[CANONICAL_COLUMNS]


def standardize_qualtrics():
    df = pd.read_csv(INTERIM_DIR / "qualtrics_responses.csv", dtype=str)
    out = pd.DataFrame(index=df.index)
    out["source_system"] = "qualtrics"
    out["source_id"] = df["response_id"]
    out["email_norm"] = normalize_email(df["sr_recipient_email"])
    out["email_secondary_norm"] = pd.NA
    out["phone_norm"] = pd.NA
    out["phone_secondary_norm"] = pd.NA
    # sr_recipient_full_name is the only reliable name field for this source
    # (see clean_qualtrics.py note); split it into first/last on first space
    # as a best-effort approximation only -- full_name_norm is the trustworthy field.
    full_name = normalize_name(df["sr_recipient_full_name"])
    split = full_name.str.split(" ", n=1, expand=True)
    out["first_name_norm"] = split[0] if 0 in split else pd.NA
    out["last_name_norm"] = split[1] if 1 in split else pd.NA
    out["full_name_norm"] = full_name
    out["address_street"] = pd.NA
    out["address_city"] = pd.NA
    out["address_state"] = pd.NA
    out["address_postal"] = pd.NA
    out["address_country"] = pd.NA
    out["birthdate"] = pd.NA
    out["deterministic_id"] = df["sr_external_reference"]
    out["created_at"] = pd.to_datetime(df["sr_start_date"], errors="coerce", utc=True)
    out["raw_source_ref"] = "qualtrics_responses.csv#" + df.index.astype(str)
    out["device_mac_address"] = pd.NA
    out["global_record_id"] = out["source_system"] + "_" + out["source_id"]
    return out[CANONICAL_COLUMNS]


def standardize_fanatics():
    df = pd.read_csv(INTERIM_DIR / "fanatics_people.csv", dtype=str)
    out = pd.DataFrame(index=df.index)
    out["source_system"] = "fanatics"
    out["source_id"] = df["Client_ID"]
    out["email_norm"] = normalize_email(df["Client_Email"])
    out["email_secondary_norm"] = pd.NA
    out["phone_norm"] = normalize_phone(df["ShipAddressTel"])
    out["phone_secondary_norm"] = pd.NA
    # NOTE (data quality finding, per team feedback on match quality):
    # Client_First/Last_Name and the Ship* fields describe the shipping
    # recipient, who can be a different person from the account/email owner
    # (e.g. a gift order). BillAddress0 -- like ShipAddress0 -- is actually a
    # NAME, not an address line; the real billing street is BillAddress1.
    # Billing name/address is a better match signal against other sources,
    # which key off the purchaser's own identity, not who they shipped to.
    bill_name_split = df["BillAddress0"].str.split(" ", n=1, expand=True)
    out["first_name_norm"] = normalize_name(bill_name_split[0] if 0 in bill_name_split else pd.NA)
    out["last_name_norm"] = normalize_name(bill_name_split[1] if 1 in bill_name_split else pd.NA)
    out["full_name_norm"] = normalize_name(df["BillAddress0"])
    out["address_street"] = df["BillAddress1"]
    out["address_city"] = df["BillAddressCity"]
    out["address_state"] = df["BillAddressState"]
    out["address_postal"] = df["BillAddressZip"]
    out["address_country"] = df["BilAddressCountry"]
    out["birthdate"] = pd.NA
    out["deterministic_id"] = pd.NA
    out["created_at"] = pd.to_datetime(df["Order Date"], errors="coerce", utc=True)
    out["raw_source_ref"] = "fanatics_people.csv#" + df.index.astype(str)
    out["device_mac_address"] = pd.NA
    out["global_record_id"] = out["source_system"] + "_" + out["source_id"]
    return out[CANONICAL_COLUMNS]


def standardize_eloqua():
    df = pd.read_csv(INTERIM_DIR / "eloqua_people.csv", dtype=str)
    out = pd.DataFrame(index=df.index)
    out["source_system"] = "eloqua"
    out["source_id"] = df["ContactID"]
    out["email_norm"] = normalize_email(df["Email Address"])
    out["email_secondary_norm"] = pd.NA
    out["phone_norm"] = normalize_phone(df["Business Phone"])
    out["phone_secondary_norm"] = normalize_phone(df["Mobile Phone"])
    out["first_name_norm"] = normalize_name(df["First Name"])
    out["last_name_norm"] = normalize_name(df["Last Name"])
    combined_first_last = (df["First Name"].fillna("") + " " + df["Last Name"].fillna("")).str.strip()
    out["full_name_norm"] = normalize_name(first_non_null(combined_first_last.replace("", pd.NA), df["Full Name"]))
    out["address_street"] = df["Address 1"]
    out["address_city"] = df["City"]
    out["address_state"] = df["State or Province"]
    out["address_postal"] = df["Zip or Postal Code"]
    out["address_country"] = df["Country"]
    out["birthdate"] = df["Birthday"]
    # SFDC Contact ID is a real cross-system key, not a fuzzy signal -- when
    # present, it's a direct pointer to a Salesforce contact record.
    out["deterministic_id"] = df["SFDC Contact ID"]
    out["created_at"] = pd.to_datetime(df["Date Created"], errors="coerce", utc=True)
    out["raw_source_ref"] = "eloqua_people.csv#" + df.index.astype(str)
    out["device_mac_address"] = pd.NA
    out["global_record_id"] = out["source_system"] + "_" + out["source_id"]
    return out[CANONICAL_COLUMNS]


def standardize_comcast():
    df = pd.read_csv(INTERIM_DIR / "comcast_devices.csv", dtype=str)
    out = pd.DataFrame(index=df.index)
    out["source_system"] = "comcast"
    out["source_id"] = df["ID"]
    out["email_norm"] = normalize_email(df["Registered Email"])
    out["email_secondary_norm"] = pd.NA
    out["phone_norm"] = normalize_phone(df["Registered Phone"])
    out["phone_secondary_norm"] = pd.NA
    # This source has no name field at all -- Wi-Fi registration only
    # collects an email, never a name.
    out["first_name_norm"] = pd.NA
    out["last_name_norm"] = pd.NA
    out["full_name_norm"] = pd.NA
    out["address_street"] = pd.NA
    out["address_city"] = pd.NA
    out["address_state"] = pd.NA
    out["address_postal"] = pd.NA
    out["address_country"] = pd.NA
    out["birthdate"] = pd.NA
    out["deterministic_id"] = pd.NA
    # NOTE (data quality finding): First Seen/Last Seen are Excel serial date
    # numbers (e.g. "46163.47083"), not date strings -- pd.to_datetime would
    # silently return NaT on every row without the explicit origin/unit.
    out["created_at"] = pd.to_datetime(
        pd.to_numeric(df["First Seen"], errors="coerce"), unit="D", origin="1899-12-30", utc=True
    ).astype("datetime64[us, UTC]")
    out["raw_source_ref"] = "comcast_devices.csv#" + df.index.astype(str)
    out["device_mac_address"] = df["MAC Address"]
    out["global_record_id"] = out["source_system"] + "_" + out["source_id"]
    return out[CANONICAL_COLUMNS]


def standardize_organizations(source: str, filename: str, id_col: str, name_col: str):
    df = pd.read_csv(INTERIM_DIR / filename, dtype=str)
    out = pd.DataFrame()
    out["source_system"] = source
    out["source_id"] = df[id_col]
    out["org_name"] = df[name_col]
    out["raw_source_ref"] = f"{filename}#" + df.index.astype(str)
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--source",
        choices=["salesforce", "vivenu", "qualtrics", "fanatics", "eloqua", "comcast"],
        default=None,
        help="Standardize only this source (default: all 6).",
    )
    args = parser.parse_args()

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    builders = {
        "salesforce": standardize_salesforce,
        "vivenu": standardize_vivenu,
        "qualtrics": standardize_qualtrics,
        "fanatics": standardize_fanatics,
        "eloqua": standardize_eloqua,
        "comcast": standardize_comcast,
    }
    if args.source is not None:
        builders = {args.source: builders[args.source]}

    print("=== standardize.py summary ===")
    for source, build in builders.items():
        out = build()
        # A column that's 100% null (e.g. device_mac_address for every
        # non-Comcast source) gets inferred as pyarrow's `null` type rather
        # than `string` when left to auto-inference -- AWS Entity Resolution
        # can't read that type. Force every non-timestamp column to a real
        # string dtype so the Parquet schema is unambiguous regardless of
        # how many nulls it contains.
        for col in out.columns:
            if col != "created_at":
                out[col] = out[col].astype("string")
        out_path = PROCESSED_DIR / f"{source}_standardized.parquet"
        out.to_parquet(out_path, engine="pyarrow", index=False)
        print(f"{source}: {len(out)} rows -> {out_path.relative_to(PROCESSED_DIR.parent.parent)}")

    org_specs = [
        ("salesforce", "salesforce_organizations.csv", "id", "name"),
        ("vivenu", "vivenu_organizations.csv", "_id", "name"),
        ("eloqua", "eloqua_organizations.csv", "ContactID", "Company"),
    ]
    if args.source is not None:
        org_specs = [spec for spec in org_specs if spec[0] == args.source]
    for source, filename, id_col, name_col in org_specs:
        out = standardize_organizations(source, filename, id_col, name_col)
        out_path = PROCESSED_DIR / f"{source}_organizations.parquet"
        out.to_parquet(out_path, engine="pyarrow", index=False)
        print(f"{source} organizations: {len(out)} rows -> {out_path.relative_to(PROCESSED_DIR.parent.parent)}")


if __name__ == "__main__":
    main()
