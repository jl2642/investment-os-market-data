"""Read-only deduplication gate for the existing exact valuation workflow.

No pricing, trade, financial or capitalization methodology is changed here.
Automatic callbacks deduplicate by completed market session and certified
financial source. Explicit manual dispatch remains the correction/replay path.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def already_accepted(market: dict, financial: dict, exact: dict) -> bool:
    for row in (market, financial, exact):
        if row.get("status") != "PASS" or row.get("trade_authority") != "NONE":
            raise ValueError("EXACT_HANDOFF_INVALID_AUTHORITY")
    if financial.get("qc_status") != "PASS_FINANCIAL_BASELINE_REBUILT":
        raise ValueError("EXACT_HANDOFF_INVALID_FINANCIAL_SOURCE")
    if (exact.get("qc_status") != "PASS_EXACT_VALUATION_REBUILT"
            or exact.get("hard_failures") != []
            or exact.get("financial_event_propagation") != "COMPLETE"):
        raise ValueError("EXACT_HANDOFF_INVALID_PRIOR_RELEASE")
    md = market["data_watermark"]
    fd = financial["data_watermark"]
    ed = exact["market_as_of_date"]
    if fd > md or ed > md:
        raise ValueError("EXACT_HANDOFF_WATERMARK_REGRESSION")
    lineage = exact["source_lineage"]
    old_financial = lineage["financial_source_commit"]
    new_financial = financial["source_commit_sha"]
    if not old_financial or not new_financial:
        raise ValueError("EXACT_HANDOFF_MISSING_FINANCIAL_IDENTITY")
    return (ed == md and old_financial == new_financial
            and exact["financial_baseline_as_of_date"] == fd)


def main() -> int:
    parser = argparse.ArgumentParser()
    for name in ("market", "financial", "exact"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    try:
        rows = [json.loads(getattr(args, name).read_text(encoding="utf-8"))
                for name in ("market", "financial", "exact")]
        return 0 if already_accepted(*rows) else 1
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(f"EXACT_HANDOFF_FAIL_CLOSED: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
