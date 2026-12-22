"""Clean the Qualtrics Survey Question Response export.

This source is response-level (one row per survey question), not
person-level, so cleaning is scoped to the recipient identity columns only.
Reads Raw_Data -> writes data/interim/qualtrics_responses.csv. Prints a
summary that belongs in docs/cleaning_log.md.
"""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from common.cleaning_utils import blank_to_null, is_missing  # noqa: E402

RAW_PATH = (
    Path(__file__).parent.parent
    / "Raw_Data"
    / "AWS - Qualtrics Survey Question Response - Sheet1.csv"
)
INTERIM_DIR = Path(__file__).parent.parent / "data" / "interim"

# NOTE (data quality finding): despite the column names, sr_recipient_first_name
# holds the respondent's FULL name (e.g. "Fan November") and
# sr_recipient_lastname actually holds a survey distribution segment/season
# label (e.g. "Loyalty Alumni Season", "Football vs. Cal") -- not a surname.
# Renamed on read so downstream code isn't misled by the source's column names.
KEEP_COLUMNS = [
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
RENAME_MAP = {
    "sr_recipient_first_name": "sr_recipient_full_name",
    "sr_recipient_lastname": "sr_recipient_segment_label",
}


def main():
    df = pd.read_csv(RAW_PATH, dtype=str)
    rows_in = len(df)

    df = df[KEEP_COLUMNS].copy().rename(columns=RENAME_MAP)
    for col in [
        "sr_recipient_email",
        "sr_recipient_full_name",
        "sr_recipient_segment_label",
        "sr_external_reference",
    ]:
        df[col] = blank_to_null(df[col])

    before_dedup = len(df)
    df = df.drop_duplicates()
    exact_dupes_dropped = before_dedup - len(df)

    # sr_recipient_segment_label is not a real surname (see note above), so it
    # cannot rescue a row that otherwise lacks an email or a full name.
    no_key_mask = is_missing(df["sr_recipient_email"]) & is_missing(df["sr_recipient_full_name"])
    no_key_dropped = int(no_key_mask.sum())
    df = df[~no_key_mask].copy()

    # response_id identifies a survey SUBMISSION, not a row -- recipient email
    # and name repeat identically on every question-row of the same
    # submission. For identity matching we want one row per respondent, not
    # one per answered question, so collapse to the first row per response_id.
    before_submission_dedup = len(df)
    df = df.drop_duplicates(subset=["response_id"], keep="first")
    multi_question_rows_collapsed = before_submission_dedup - len(df)

    INTERIM_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(INTERIM_DIR / "qualtrics_responses.csv", index=False)

    print("=== clean_qualtrics.py summary ===")
    print(f"rows in:                             {rows_in}")
    print(f"exact full-row dupes dropped:         {exact_dupes_dropped}")
    print(f"no-key rows dropped:                 {no_key_dropped}")
    print(f"extra question-rows collapsed:       {multi_question_rows_collapsed}")
    print(f"response rows written (1/submission): {len(df)}")


if __name__ == "__main__":
    main()
