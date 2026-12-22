"""Fanatics-specific cleaning quirk: collapse order line items into one row
per customer, keeping their most recent order.

This source is one row per order LINE ITEM, not per customer -- the same
customer (Client_ID) repeats across every item in every order they've placed.
Sorting by order date before deduplicating keeps the row from their most
recent order, since their shipping address/phone on a more recent order is
more likely to still be current.
"""

import pandas as pd

from ..cleaning_steps import register_step


def collapse_to_most_recent_order(
    df: pd.DataFrame, *, customer_id_column: str, order_date_column: str
) -> pd.DataFrame:
    df = df.assign(_order_date_parsed=pd.to_datetime(df[order_date_column], errors="coerce"))
    df = df.sort_values("_order_date_parsed", ascending=False)
    df = df.drop_duplicates(subset=[customer_id_column], keep="first")
    return df.drop(columns=["_order_date_parsed"])


register_step("fanatics_collapse_to_most_recent_order", collapse_to_most_recent_order)
