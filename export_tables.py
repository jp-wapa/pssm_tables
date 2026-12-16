"""Export pandas DataFrames to the JSON format the site reads.

Usage from your own pipeline:

    from export_tables import export_table
    export_table(df, "customers", title="Customers", out_dir="site/data")

The site then shows it at:  table.html?t=customers
"""
import json
from pathlib import Path

import pandas as pd


def export_table(df: pd.DataFrame, name: str, title: str | None = None,
                 out_dir: str | Path = "site/data",
                 include_index: bool | str = "auto") -> Path:
    """Write df to <out_dir>/<name>.json (compact, array-of-arrays).

    include_index controls whether the DataFrame index becomes the first
    column(s) of the table:
      "auto" (default) - include it unless it is the plain 0..N-1 row counter
                         (so a station index is kept, a meaningless one is not)
      True             - always include it
      False            - never include it
    """
    df = df.copy()

    # Keep the index as real column(s) instead of silently dropping it
    default_index = isinstance(df.index, pd.RangeIndex) and df.index.names == [None]
    if include_index is True or (include_index == "auto" and not default_index):
        # Give unnamed index levels a readable header ("Index", "Index 2", ...)
        n = df.index.nlevels
        df.index.names = [
            nm if nm is not None else ("Index" if n == 1 else f"Index {i + 1}")
            for i, nm in enumerate(df.index.names)
        ]
        try:
            df = df.reset_index()
        except ValueError:
            raise ValueError(
                f"Index name(s) {list(df.index.names)} in table '{name}' clash with "
                "an existing column. Rename one (e.g. df.index.name = 'Station ID') "
                "or drop the duplicate column."
            ) from None

    # Column names must be unique and plain strings
    df.columns = [str(c) for c in df.columns]
    dupes = df.columns[df.columns.duplicated()].unique().tolist()
    if dupes:
        raise ValueError(
            f"Duplicate column name(s) {dupes} in table '{name}'. "
            "Rename the index or column (e.g. df.index.name = 'Station ID')."
        )

    # Dates -> readable text ("2026-09-01", or with time if any value has one).
    # Sorting still works because ISO-style text sorts chronologically.
    for col in df.select_dtypes(include=["datetime", "datetimetz"]).columns:
        has_time = (df[col].dropna() != df[col].dropna().dt.normalize()).any()
        df[col] = df[col].dt.strftime("%Y-%m-%d %H:%M:%S" if has_time else "%Y-%m-%d")

    # to_json handles NaN/NaT -> null
    split = json.loads(df.to_json(orient="split", index=False))

    payload = {
        "title": title or name,
        "columns": split["columns"],
        "data": split["data"],
    }

    out = Path(out_dir) / f"{name}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    return out


if __name__ == "__main__":
    # Demo: writes two sample tables so you can see the site working
    demo1 = pd.DataFrame({
        "ID": range(1, 51),
        "Name": [f"Item {i}" for i in range(1, 51)],
        "Category": ["Reference", "Operational", "Analytics", "Transaction", None] * 10,
        "Value": [round(i * 1.37, 2) for i in range(1, 51)],
        "Updated": pd.date_range("2026-09-01", periods=50, freq="D"),
    })
    demo2 = pd.DataFrame({
        "Sensor": ["S-01", "S-02", "S-03", "S-04"],
        "Location": ["Plant A", "Plant A", "Plant B", None],
        "Reading": [12.5, 13.1, None, 9.8],
    })
    # Stations live in the index here; it is exported as the first column
    demo2 = demo2.set_index("Sensor").rename_axis("Station")
    print(export_table(demo1, "demo_items", title="Demo Items"))
    print(export_table(demo2, "demo_sensors", title="Demo Sensors"))
