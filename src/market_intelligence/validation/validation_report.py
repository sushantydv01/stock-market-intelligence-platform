"""Machine-readable and human-readable validation reporting models."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field


class TickerValidationSummary(BaseModel):
    """Validation and ingestion summary for a single ticker."""

    ticker: str
    ingestion_status: Literal["success", "failed", "partial"]
    raw_row_count: int = 0
    accepted_row_count: int = 0
    invalid_row_count: int = 0
    earliest_date: date | None = None
    latest_date: date | None = None
    duplicate_count: int = 0
    missing_required_fields: int = 0
    invalid_numeric_values: int = 0
    invalid_ohlc_relationships: int = 0
    missing_or_invalid_adj_close: int = 0
    corporate_action_count: int = 0
    unobserved_weekdays_count: int = 0
    error_message: str | None = None


class PipelineValidationReport(BaseModel):
    """Aggregate report covering an ingestion + validation pipeline run."""

    run_id: str
    generated_at: str
    source: str
    mode: Literal["full", "incremental"]
    overall_status: Literal["success", "partial_failure", "failed"]
    total_raw_records: int = 0
    total_curated_records: int = 0
    total_invalid_records: int = 0
    total_corporate_actions: int = 0
    tickers: list[TickerValidationSummary] = Field(default_factory=list)


def format_validation_summary(report: PipelineValidationReport) -> str:
    """Render a concise human-readable summary of a pipeline validation report."""
    lines = [
        f"Pipeline Run: {report.run_id} ({report.mode}, status={report.overall_status})",
        f"Generated At: {report.generated_at} | Source: {report.source}",
        (
            f"Totals: raw={report.total_raw_records}, "
            f"curated={report.total_curated_records}, "
            f"invalid={report.total_invalid_records}, "
            f"corporate_actions={report.total_corporate_actions}"
        ),
        "-" * 78,
    ]
    for item in report.tickers:
        span = (
            f"{item.earliest_date}..{item.latest_date}"
            if item.earliest_date and item.latest_date
            else "N/A"
        )
        line = (
            f"{item.ticker:<6} | {item.ingestion_status:<7} | rows={item.accepted_row_count:<5} | "
            f"invalid={item.invalid_row_count:<3} | dups={item.duplicate_count:<2} | "
            f"corp_actions={item.corporate_action_count:<3} | {span}"
        )
        if item.error_message:
            line += f" | err={item.error_message}"
        lines.append(line)
    return "\n".join(lines)


def write_validation_report(
    report: PipelineValidationReport,
    json_path: Path,
    summary_path: Path | None = None,
) -> Path:
    """Write machine-readable JSON (and optional text summary) validation reports."""
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    if summary_path is not None:
        summary_path.parent.mkdir(parents=True, exist_ok=True)
        summary_path.write_text(format_validation_summary(report) + "\n", encoding="utf-8")
    return json_path
