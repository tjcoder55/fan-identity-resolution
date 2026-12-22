"""Comcast-specific cleaning quirk: normalize MAC address casing.

MAC addresses in this source are the only device identifier available and
appear with inconsistent casing; uppercasing keeps them comparable.
"""

import pandas as pd

from ..cleaning_steps import register_step


def uppercase_mac(df: pd.DataFrame, *, column: str) -> pd.DataFrame:
    df = df.copy()
    df[column] = df[column].str.upper()
    return df


register_step("comcast_uppercase_mac", uppercase_mac)
