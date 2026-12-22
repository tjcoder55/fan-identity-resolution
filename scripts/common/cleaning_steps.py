"""Modular, reusable cleaning steps.

Every step has the uniform signature ``(df, **params) -> df``, except
``route_organizations`` which returns ``(people_df, organizations_df)`` since
it's a genuine split rather than a transform. Steps are registered by name in
STEP_REGISTRY and composed per-source in ``source_configs.py`` -- adding a new
reusable data-quality fix means adding a function here and registering it via
``register_step``. A fix that doesn't generalize across sources belongs in
``quirks/<source>.py`` instead, registered into this same registry so it plugs
into the same mechanism as a generic step.
"""

from typing import Callable

import pandas as pd

from .cleaning_utils import blank_to_null, is_missing, normalize_email, normalize_name, normalize_phone


def normalize_nulls(df: pd.DataFrame, *, columns: list[str]) -> pd.DataFrame:
    df = df.copy()
    for col in columns:
        df[col] = blank_to_null(df[col])
    return df


def normalize_email_step(df: pd.DataFrame, *, column: str) -> pd.DataFrame:
    df = df.copy()
    df[column] = normalize_email(df[column])
    return df


def normalize_phone_step(df: pd.DataFrame, *, column: str) -> pd.DataFrame:
    df = df.copy()
    df[column] = normalize_phone(df[column])
    return df


def normalize_name_step(df: pd.DataFrame, *, columns: list[str]) -> pd.DataFrame:
    df = df.copy()
    for col in columns:
        df[col] = normalize_name(df[col])
    return df


def drop_exact_duplicates(df: pd.DataFrame, *, subset: list[str] | None = None) -> pd.DataFrame:
    return df.drop_duplicates(subset=subset)


def drop_rows_missing_all_keys(df: pd.DataFrame, *, key_columns: list[str]) -> pd.DataFrame:
    """Drop a row only if EVERY listed column is missing on it."""
    mask = pd.Series(True, index=df.index)
    for col in key_columns:
        mask &= is_missing(df[col])
    return df[~mask].copy()


def route_organizations(
    df: pd.DataFrame,
    *,
    name_columns: list[str],
    markers: tuple,
    mode: str = "blank_first_and_marker_in_last",
) -> tuple:
    """Split organizational (non-person) rows out of df.

    Returns (people_df, organizations_df).

    mode="blank_first_and_marker_in_last": name_columns[0] is blank AND
      name_columns[1] contains a marker word (Salesforce/Vivenu/Fanatics
      pattern -- the org's name sits entirely in the "last name" field).
    mode="marker_in_any_name_column": any of name_columns contains a marker
      word, regardless of whether other fields are blank (Eloqua's pattern --
      org accounts there have the org's name split across BOTH fields, e.g.
      "Stanford Athletics" / "Ticket Office", so neither is blank).
    """
    if mode == "blank_first_and_marker_in_last":
        first_col, last_col = name_columns[0], name_columns[1]

        def is_org(row):
            if not pd.isna(row[first_col]):
                return False
            last = row[last_col]
            if pd.isna(last):
                return False
            return any(marker in last.lower() for marker in markers)

    elif mode == "marker_in_any_name_column":

        def is_org(row):
            for col in name_columns:
                value = row[col]
                if not pd.isna(value) and any(marker in value.lower() for marker in markers):
                    return True
            return False

    else:
        raise ValueError(f"Unknown route_organizations mode: {mode!r}")

    org_mask = df.apply(is_org, axis=1)
    return df[~org_mask].copy(), df[org_mask].copy()


STEP_REGISTRY: dict[str, Callable] = {
    "normalize_nulls": normalize_nulls,
    "normalize_email": normalize_email_step,
    "normalize_phone": normalize_phone_step,
    "normalize_name": normalize_name_step,
    "drop_exact_duplicates": drop_exact_duplicates,
    "drop_rows_missing_all_keys": drop_rows_missing_all_keys,
    "route_organizations": route_organizations,
}


def register_step(name: str, func: Callable) -> None:
    """Register a new step (e.g. a source-specific quirk from quirks/*.py)
    under `name`, so a SourceConfig.steps list can reference it exactly like
    a generic step."""
    if name in STEP_REGISTRY:
        raise ValueError(f"Step {name!r} is already registered")
    STEP_REGISTRY[name] = func
