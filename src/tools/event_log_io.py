"""Read supported local event-log file formats."""

from pathlib import Path

import pandas as pd


SUPPORTED_EVENT_LOG_EXTENSIONS = {".csv", ".xlsx"}


def read_event_log(path: str | Path) -> pd.DataFrame:
    """Load a CSV or the first worksheet of an XLSX event log."""
    source = Path(path)
    suffix = source.suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(source, on_bad_lines="error")
    if suffix == ".xlsx":
        return pd.read_excel(source, sheet_name=0, engine="openpyxl")
    raise ValueError(f"Unsupported event-log format: {suffix or 'none'}")
