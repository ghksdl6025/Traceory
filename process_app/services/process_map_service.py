from pathlib import Path
from typing import Literal

import pandas as pd

from process_app.schemas.api_log_profile import LogColumnMapping
from process_app.schemas.api_process_map import (
    ProcessMapEdge,
    ProcessMapNode,
    ProcessMapResponse,
    ProcessMapSummary,
)
from process_app.services.log_profile_service import _detect_mapping, _read_csv
from process_app.services.log_service import LogService


class ProcessMapService:
    def __init__(self, log_service: LogService | None = None) -> None:
        self.log_service = log_service or LogService()

    def build_map(
        self,
        log_id: str,
        metric: Literal["frequency", "performance"] = "frequency",
        max_nodes: int = 100,
        max_edges: int = 200,
    ) -> ProcessMapResponse | None:
        log = self.log_service.get_log(log_id)
        if log is None:
            return None

        df = _read_csv(Path(log.stored_path))
        mapping = log.column_mapping or _detect_mapping(list(df.columns))
        warnings = _mapping_warnings(df, mapping)
        if df.empty:
            warnings.append("empty_log")
        if warnings and any(code in warnings for code in ["missing_case_column", "missing_activity_column", "empty_log"]):
            return ProcessMapResponse(
                log_id=log_id,
                metric=metric,
                mapping=mapping,
                warnings=warnings,
                summary=ProcessMapSummary(event_count=len(df)),
            )

        nodes, starts, ends, case_count = _nodes(df, mapping)
        work, timestamp_ok = _sorted_events(df, mapping)
        if mapping.timestamp_column is None or mapping.timestamp_column not in df.columns:
            warnings.append("missing_timestamp")
        elif not timestamp_ok:
            warnings.append("timestamp_parse_failure")

        edges = _edges(work, mapping, timestamp_ok)
        nodes = sorted(nodes, key=lambda node: (-node.count, node.label))[:max_nodes]
        allowed = {node.id for node in nodes}
        edges = [
            edge for edge in sorted(edges, key=lambda edge: (-edge.count, edge.source, edge.target))
            if edge.source in allowed and edge.target in allowed
        ][:max_edges]

        return ProcessMapResponse(
            log_id=log_id,
            metric=metric,
            mapping=mapping,
            nodes=nodes,
            edges=edges,
            warnings=warnings,
            summary=ProcessMapSummary(
                case_count=case_count,
                event_count=len(df),
                activity_count=len(nodes),
                edge_count=len(edges),
                start_activity_count=len(starts),
                end_activity_count=len(ends),
            ),
        )


def _mapping_warnings(df: pd.DataFrame, mapping: LogColumnMapping) -> list[str]:
    warnings = []
    if not mapping.case_id_column or mapping.case_id_column not in df.columns:
        warnings.append("missing_case_column")
    if not mapping.activity_column or mapping.activity_column not in df.columns:
        warnings.append("missing_activity_column")
    return warnings


def _nodes(
    df: pd.DataFrame,
    mapping: LogColumnMapping,
) -> tuple[list[ProcessMapNode], set[str], set[str], int]:
    case_col = mapping.case_id_column
    activity_col = mapping.activity_column
    work = df.dropna(subset=[case_col, activity_col]).copy()
    work[activity_col] = work[activity_col].astype(str)
    grouped = work.groupby(case_col, sort=False)
    starts = set(grouped[activity_col].first().astype(str))
    ends = set(grouped[activity_col].last().astype(str))
    activity_counts = work[activity_col].value_counts()
    case_counts = work.groupby(activity_col)[case_col].nunique()
    nodes = [
        ProcessMapNode(
            id=str(activity),
            label=str(activity),
            count=int(count),
            case_count=int(case_counts.get(activity, 0)),
            is_start=str(activity) in starts,
            is_end=str(activity) in ends,
        )
        for activity, count in activity_counts.items()
    ]
    return nodes, starts, ends, int(work[case_col].nunique())


def _sorted_events(df: pd.DataFrame, mapping: LogColumnMapping) -> tuple[pd.DataFrame, bool]:
    case_col = mapping.case_id_column
    activity_col = mapping.activity_column
    work = df.dropna(subset=[case_col, activity_col]).copy()
    work[activity_col] = work[activity_col].astype(str)
    timestamp_col = mapping.timestamp_column
    if not timestamp_col or timestamp_col not in work.columns:
        return work, False

    work["_ts"] = pd.to_datetime(work[timestamp_col], errors="coerce")
    timestamp_ok = not work["_ts"].isna().all()
    if timestamp_ok:
        work = work.sort_values([case_col, "_ts"], na_position="last")
    return work, timestamp_ok


def _edges(df: pd.DataFrame, mapping: LogColumnMapping, timestamp_ok: bool) -> list[ProcessMapEdge]:
    case_col = mapping.case_id_column
    activity_col = mapping.activity_column
    rows = []
    for case_id, case_df in df.groupby(case_col, sort=False):
        events = case_df.to_dict(orient="records")
        for current, nxt in zip(events, events[1:]):
            waiting = None
            if timestamp_ok and pd.notna(current.get("_ts")) and pd.notna(nxt.get("_ts")):
                waiting = (nxt["_ts"] - current["_ts"]).total_seconds()
            rows.append({
                "case_id": case_id,
                "source": current[activity_col],
                "target": nxt[activity_col],
                "waiting_seconds": waiting,
            })
    if not rows:
        return []

    edges = []
    edge_df = pd.DataFrame(rows)
    for (source, target), group in edge_df.groupby(["source", "target"], sort=False):
        waits = group["waiting_seconds"].dropna()
        edges.append(ProcessMapEdge(
            source=str(source),
            target=str(target),
            count=len(group),
            case_count=int(group["case_id"].nunique()),
            avg_waiting_seconds=float(waits.mean()) if not waits.empty else None,
            median_waiting_seconds=float(waits.median()) if not waits.empty else None,
        ))
    return edges
