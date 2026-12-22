"""Qualtrics-specific cleaning quirk: collapse survey question rows into one
row per submission.

response_id identifies a SUBMISSION, not a row -- this source is one row per
survey question, so the same respondent's email/name repeats identically
across every question-row of a submission. Left un-collapsed, this feeds
near-duplicate rows into Entity Resolution for the same person from a single
source -- noise, not a real matching signal.
"""

import pandas as pd

from ..cleaning_steps import register_step


def collapse_submissions(df: pd.DataFrame, *, submission_id_column: str) -> pd.DataFrame:
    return df.drop_duplicates(subset=[submission_id_column], keep="first")


register_step("qualtrics_collapse_submissions", collapse_submissions)
