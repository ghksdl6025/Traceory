"""Read supported local event-log file formats."""

import csv
import codecs
import gzip
from dataclasses import dataclass
from datetime import datetime
from io import StringIO
from itertools import islice
from pathlib import Path
import re
from uuid import UUID

import pandas as pd


SUPPORTED_EVENT_LOG_EXTENSIONS = {".csv", ".csv.gz", ".xlsx"}


@dataclass(frozen=True)
class DelimitedTextFormat:
    encoding: str
    delimiter: str
    has_header: bool


@dataclass(frozen=True)
class SourceStructure:
    """Confirmed (or detected) interpretation of the first spreadsheet row."""
    header_mode: str
    columns: list[str]
    source_row_offset: int


def detect_delimited_text_format(path: str | Path) -> DelimitedTextFormat:
    """Detect common spreadsheet-export CSV conventions without losing rows."""
    source = Path(path)
    encoding = _detect_encoding(source)
    with _open_binary(source) as handle:
        sample = handle.read(65536)
    text = sample.decode(encoding)

    sniffer = csv.Sniffer()
    try:
        delimiter = sniffer.sniff(text, delimiters=",;\t|").delimiter
    except csv.Error:
        first_line = text.splitlines()[0] if text.splitlines() else ""
        delimiter = max(",;\t|", key=first_line.count) if first_line else ","

    try:
        has_header = sniffer.has_header(text)
    except (csv.Error, ValueError):
        has_header = False
    rows = list(islice(csv.reader(StringIO(text), delimiter=delimiter), 21))
    first_row = rows[0] if rows else []
    if first_row and _looks_like_data(first_row[0]):
        has_header = False
    elif _looks_like_header(first_row, rows[1:]):
        has_header = True
    return DelimitedTextFormat(encoding, delimiter, has_header)


def _detect_encoding(path: Path) -> str:
    decoder = codecs.getincrementaldecoder("utf-8-sig")()
    try:
        with _open_binary(path) as handle:
            while chunk := handle.read(1024 * 1024):
                if b"\x00" in chunk:
                    raise UnicodeDecodeError("utf-8", chunk, 0, 1, "NUL byte in text file")
                decoder.decode(chunk)
        decoder.decode(b"", final=True)
    except UnicodeDecodeError as exc:
        if exc.reason == "NUL byte in text file":
            raise
        return "cp1252"
    return "utf-8-sig"


def _looks_like_data(value: str) -> bool:
    value = value.strip()
    for parser in (float, datetime.fromisoformat, UUID):
        try:
            parser(value)
            return True
        except (ValueError, TypeError):
            pass
    return False


def _looks_like_header(first_row: list[str], data_rows: list[list[str]]) -> bool:
    """Recover obvious spreadsheet headers when csv.Sniffer misses them."""
    labels = [value.strip() for value in first_row]
    if (
        not data_rows
        or not labels
        or any(not label for label in labels)
        or len({label.casefold() for label in labels}) != len(labels)
        or not all(re.fullmatch(r"[A-Za-z][A-Za-z0-9 _./:()\-]*", label) for label in labels)
    ):
        return False

    data_shaped_columns = 0
    for index in range(len(labels)):
        values = [row[index].strip() for row in data_rows if len(row) > index and row[index].strip()]
        if values and sum(_looks_like_data(value) for value in values) >= len(values) * 0.8:
            data_shaped_columns += 1
    return data_shaped_columns >= max(2, len(labels) // 3)


def detect_source_structure(path: str | Path) -> SourceStructure:
    """Detect a safe default without treating detection as user confirmation."""
    source = Path(path)
    if _is_csv(source):
        detected = detect_delimited_text_format(source)
        with _open_text(source, detected.encoding) as handle:
            first_row = next(csv.reader(handle, delimiter=detected.delimiter), [])
        has_header = detected.has_header
    elif source.suffix.lower() == ".xlsx":
        raw = pd.read_excel(source, sheet_name=0, header=None, engine="openpyxl")
        rows = raw.head(21).fillna("").astype(str).values.tolist()
        first_row = rows[0] if rows else []
        has_header = _looks_like_header(first_row, rows[1:])
    else:
        raise ValueError(f"Unsupported event-log format: {source.suffix.lower() or 'none'}")
    columns = [str(value).strip() for value in first_row] if has_header else [
        f"Column {index}" for index in range(1, len(first_row) + 1)
    ]
    return SourceStructure(
        header_mode="first_row_is_names" if has_header else "all_rows_are_data",
        columns=columns,
        source_row_offset=2 if has_header else 1,
    )


def read_event_log(path: str | Path, structure: SourceStructure | None = None) -> pd.DataFrame:
    """Load a source using its one authoritative row-1 interpretation."""
    source = Path(path)
    suffix = ".csv" if _is_csv(source) else source.suffix.lower()
    structure = structure or detect_source_structure(source)
    header = 0 if structure.header_mode == "first_row_is_names" else None
    if suffix == ".csv":
        detected = detect_delimited_text_format(source)
        frame = pd.read_csv(
            source,
            encoding=detected.encoding,
            header=header,
            keep_default_na=False,
            na_values=[""],
            on_bad_lines="error",
            sep=detected.delimiter,
        )
    elif suffix == ".xlsx":
        frame = pd.read_excel(
            source,
            sheet_name=0,
            header=header,
            engine="openpyxl",
            keep_default_na=False,
            na_values=[""],
        )
    else:
        raise ValueError(f"Unsupported event-log format: {suffix or 'none'}")
    if len(structure.columns) != len(frame.columns):
        raise ValueError("Confirmed column labels do not match the uploaded source.")
    frame.columns = structure.columns
    return frame


def _is_csv(path: Path) -> bool:
    return path.name.lower().endswith((".csv", ".csv.gz"))


def _open_binary(path: Path):
    return gzip.open(path, "rb") if path.name.lower().endswith(".gz") else path.open("rb")


def _open_text(path: Path, encoding: str):
    return gzip.open(path, "rt", newline="", encoding=encoding) if path.name.lower().endswith(".gz") else path.open("r", newline="", encoding=encoding)
