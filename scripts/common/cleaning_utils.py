"""Shared normalization helpers used by every clean_*.py and standardize.py.

Kept deliberately small and dependency-free (pandas only) so the same
functions can be lifted into the production pipeline later without pulling
along any of today's script-specific plumbing.
"""

import re

import pandas as pd

LITERAL_NULL_STRINGS = {"", "nan", "none", "null", "n/a", "na"}


def blank_to_null(series: pd.Series) -> pd.Series:
    """Treat empty strings, literal 'nan'/'none'/'null' text, and asterisk
    placeholders ('*', '**', ...) as real nulls.

    The asterisk case is a real finding from the Vivenu export: address_street/
    city/state/postal use '*' or '**' as a redacted/unknown-value placeholder
    in ~4% of rows (e.g. 70/1666 for address_street) rather than leaving the
    field empty.
    """
    stripped = series.astype("string").str.strip()
    is_literal_null = stripped.str.lower().isin(LITERAL_NULL_STRINGS)
    is_asterisk_placeholder = stripped.str.match(r"^\*+$", na=False)
    return stripped.mask(is_literal_null | is_asterisk_placeholder | stripped.isna(), pd.NA)


def normalize_email(series: pd.Series) -> pd.Series:
    cleaned = blank_to_null(series).str.lower()
    valid = cleaned.str.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", na=False)
    return cleaned.where(valid, pd.NA)


def normalize_phone(series: pd.Series) -> pd.Series:
    """Digits-only -> +1XXXXXXXXXX for 10-digit or 11-digit (leading 1) US numbers.

    Anything that doesn't fit a US 10/11-digit pattern is left null rather than
    guessed at, since a wrong area-code assumption is worse than a missing phone.
    """
    digits = blank_to_null(series).str.replace(r"\D", "", regex=True)

    def to_e164(d):
        if pd.isna(d):
            return pd.NA
        if len(d) == 10:
            return "+1" + d
        if len(d) == 11 and d.startswith("1"):
            return "+" + d
        return pd.NA

    return digits.apply(to_e164)


def normalize_name(series: pd.Series) -> pd.Series:
    """Trim, collapse internal whitespace, title-case while respecting hyphens/apostrophes."""
    cleaned = blank_to_null(series).str.replace(r"\s+", " ", regex=True)

    def title_case(name):
        if pd.isna(name):
            return pd.NA
        parts = re.split(r"([\s\-'])", name)
        return "".join(p.capitalize() if p not in (" ", "-", "'") else p for p in parts)

    return cleaned.apply(title_case)


def is_missing(series: pd.Series) -> pd.Series:
    return blank_to_null(series).isna()
