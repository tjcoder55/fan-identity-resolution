"""Declarative per-source cleaning configuration.

Each SourceConfig fully replaces one of the old clean_*.py scripts' main()
bodies: select+rename the raw columns, then run an ordered list of
(step_name, params) tuples resolved against cleaning_steps.STEP_REGISTRY.
Adding a data-quality fix to a source means inserting one tuple into its
`steps` list; a fix that doesn't generalize across sources is a new function
in quirks/<source>.py, registered under a new name, referenced here the same
way as a generic step.

A "route_organizations" entry is a split, not a transform: everything in
`steps` AFTER it applies only to the people side. Exactly one such entry is
allowed per source (or zero, for sources with no organizational rows).
"""

from dataclasses import dataclass, field


@dataclass
class SourceConfig:
    name: str
    raw_filename: str
    keep_columns: list[str]
    rename_map: dict[str, str] = field(default_factory=dict)
    steps: list[tuple[str, dict]] = field(default_factory=list)
    people_output_filename: str = ""
    organizations_output_filename: str | None = None


SALESFORCE_KEEP_COLUMNS = [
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

SALESFORCE = SourceConfig(
    name="salesforce",
    raw_filename="AWS - Salesforce Contacts - Sheet1.csv",
    keep_columns=SALESFORCE_KEEP_COLUMNS,
    steps=[
        ("normalize_nulls", {"columns": SALESFORCE_KEEP_COLUMNS}),
        ("drop_exact_duplicates", {}),
        (
            "drop_rows_missing_all_keys",
            {"key_columns": ["email", "phone", "first_name", "last_name"]},
        ),
        (
            "route_organizations",
            {
                "name_columns": ["first_name", "last_name"],
                "markers": ("pack ", "troop ", "company", "association", "club", "office", "team"),
                "mode": "blank_first_and_marker_in_last",
            },
        ),
    ],
    people_output_filename="salesforce_people.csv",
    organizations_output_filename="salesforce_organizations.csv",
)


VIVENU_KEEP_COLUMNS = [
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

VIVENU = SourceConfig(
    name="vivenu",
    raw_filename="AWS - Vivenu Customers - Sheet1.csv",
    keep_columns=VIVENU_KEEP_COLUMNS,
    steps=[
        ("normalize_nulls", {"columns": VIVENU_KEEP_COLUMNS}),
        ("drop_exact_duplicates", {}),
        (
            "vivenu_unpack_json_fields",
            {"location_column": "location", "extrafields_column": "extrafields"},
        ),
        (
            "drop_rows_missing_all_keys",
            {"key_columns": ["primaryemail", "phone", "prename", "lastname"]},
        ),
        (
            "route_organizations",
            {
                "name_columns": ["name"],
                "markers": ("ticket office", "athletics", "company", "association", "club", "office", "team"),
                "mode": "marker_in_any_name_column",
            },
        ),
    ],
    people_output_filename="vivenu_people.csv",
    organizations_output_filename="vivenu_organizations.csv",
)


QUALTRICS_KEEP_COLUMNS = [
    "response_id",
    "sr_recipient_email",
    "sr_recipient_first_name",
    "sr_recipient_lastname",
    "sr_external_reference",
    "survey_name",
    "survey_id",
    "question",
    "response_text",
    "response_label",
    "sr_start_date",
    "sr_finished",
]

QUALTRICS_RENAME_MAP = {
    "sr_recipient_first_name": "sr_recipient_full_name",
    "sr_recipient_lastname": "sr_recipient_segment_label",
}

QUALTRICS = SourceConfig(
    name="qualtrics",
    raw_filename="AWS - Qualtrics Survey Question Response - Sheet1.csv",
    keep_columns=QUALTRICS_KEEP_COLUMNS,
    rename_map=QUALTRICS_RENAME_MAP,
    steps=[
        (
            "normalize_nulls",
            {
                "columns": [
                    "sr_recipient_email",
                    "sr_recipient_full_name",
                    "sr_recipient_segment_label",
                    "sr_external_reference",
                ]
            },
        ),
        ("drop_exact_duplicates", {}),
        (
            "drop_rows_missing_all_keys",
            {"key_columns": ["sr_recipient_email", "sr_recipient_full_name"]},
        ),
        ("qualtrics_collapse_submissions", {"submission_id_column": "response_id"}),
    ],
    people_output_filename="qualtrics_responses.csv",
    organizations_output_filename=None,
)


FANATICS_KEEP_COLUMNS = [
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
    # NOTE (data quality finding): BillAddress0 -- like ShipAddress0 -- is
    # actually a NAME, not an address line 1; the real billing street is
    # BillAddress1. Billing name/address typically belongs to the person who
    # owns the account/email (the purchaser), whereas Client_First/Last_Name
    # and the Ship* fields describe the shipping recipient, who can be a
    # different person (e.g. a gift). BilAddressCountry is misspelled in the
    # raw export (missing the second "l") -- kept as-is to match the source.
    "BillAddress0",
    "BillAddress1",
    "BillAddressCity",
    "BillAddressState",
    "BilAddressCountry",
    "BillAddressZip",
    "Order Date",
]

FANATICS = SourceConfig(
    name="fanatics",
    raw_filename="SAMPLE - Fanatics (Merchandise) - Sheet1.csv",
    keep_columns=FANATICS_KEEP_COLUMNS,
    steps=[
        ("normalize_nulls", {"columns": FANATICS_KEEP_COLUMNS}),
        ("drop_exact_duplicates", {}),
        (
            "drop_rows_missing_all_keys",
            {
                "key_columns": [
                    "Client_Email",
                    "ShipAddressTel",
                    "Client_First_Name",
                    "Client_Last_Name",
                ]
            },
        ),
        (
            "route_organizations",
            {
                "name_columns": ["Client_First_Name", "Client_Last_Name"],
                "markers": (
                    "pack ",
                    "troop ",
                    "company",
                    "association",
                    "club",
                    "office",
                    "team",
                    "athletics",
                ),
                "mode": "blank_first_and_marker_in_last",
            },
        ),
        (
            "fanatics_collapse_to_most_recent_order",
            {"customer_id_column": "Client_ID", "order_date_column": "Order Date"},
        ),
    ],
    people_output_filename="fanatics_people.csv",
    organizations_output_filename="fanatics_organizations.csv",
)


ELOQUA_KEEP_COLUMNS = [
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

ELOQUA = SourceConfig(
    name="eloqua",
    raw_filename="SAMPLE - Eloqua Customers (Email Marketing) - Sheet1.csv",
    keep_columns=ELOQUA_KEEP_COLUMNS,
    steps=[
        ("normalize_nulls", {"columns": ELOQUA_KEEP_COLUMNS}),
        ("drop_exact_duplicates", {}),
        (
            "drop_rows_missing_all_keys",
            {"key_columns": ["Email Address", "Business Phone", "First Name", "Last Name"]},
        ),
        (
            "route_organizations",
            {
                "name_columns": ["First Name", "Last Name"],
                "markers": (
                    "pack ",
                    "troop ",
                    "company",
                    "association",
                    "club",
                    "office",
                    "ticket",
                    "team",
                    "athletics",
                ),
                "mode": "marker_in_any_name_column",
            },
        ),
    ],
    people_output_filename="eloqua_people.csv",
    organizations_output_filename="eloqua_organizations.csv",
)


COMCAST_KEEP_COLUMNS = [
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

COMCAST = SourceConfig(
    name="comcast",
    raw_filename="SAMPLE - Comcast WiFi Captive Portal - Sheet1.csv",
    keep_columns=COMCAST_KEEP_COLUMNS,
    steps=[
        ("normalize_nulls", {"columns": COMCAST_KEEP_COLUMNS}),
        ("comcast_uppercase_mac", {"column": "MAC Address"}),
        ("drop_exact_duplicates", {}),
        ("drop_rows_missing_all_keys", {"key_columns": ["Registered Email"]}),
    ],
    people_output_filename="comcast_devices.csv",
    organizations_output_filename=None,
)


SOURCE_CONFIGS: dict[str, SourceConfig] = {
    "salesforce": SALESFORCE,
    "vivenu": VIVENU,
    "qualtrics": QUALTRICS,
    "fanatics": FANATICS,
    "eloqua": ELOQUA,
    "comcast": COMCAST,
}
