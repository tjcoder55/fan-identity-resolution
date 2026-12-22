"""Vivenu-specific cleaning quirk: unpack the JSON-encoded location/extrafields
columns into flat address columns and a paciolan_id.

The raw export stores structured data as JSON strings in a single column
(e.g. location='{"street": "...", "city": "..."}') -- no other source in this
pipeline does this, so it isn't a generic step.
"""

import json

import pandas as pd

from ..cleaning_steps import register_step
from ..cleaning_utils import blank_to_null


def parse_json_field(value):
    if pd.isna(value):
        return {}
    try:
        parsed = json.loads(value)
        return parsed if isinstance(parsed, dict) else {}
    except (json.JSONDecodeError, TypeError):
        return {}


def unpack_json_fields(
    df: pd.DataFrame, *, location_column: str, extrafields_column: str
) -> pd.DataFrame:
    df = df.copy()

    address = df[location_column].apply(parse_json_field)
    df["address_street"] = blank_to_null(address.apply(lambda d: d.get("street")))
    df["address_city"] = blank_to_null(address.apply(lambda d: d.get("city")))
    df["address_state"] = blank_to_null(address.apply(lambda d: d.get("state")))
    df["address_postal"] = blank_to_null(address.apply(lambda d: d.get("postal")))
    df["address_country"] = blank_to_null(address.apply(lambda d: d.get("country")))

    extra = df[extrafields_column].apply(parse_json_field)
    df["paciolan_id"] = extra.apply(lambda d: d.get("paciolan_id"))

    return df.drop(columns=[location_column, extrafields_column])


register_step("vivenu_unpack_json_fields", unpack_json_fields)
