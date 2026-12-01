from pathlib import Path

from scripts.summarize_occ_r2b2_valuation_context import build_summary

ROOT = Path(__file__).resolve().parents[1]


def _valid_payloads():
    market = {
        "status": "PASS",
        "data_watermark": "2026-08-28",
        "trade_authority": "NONE",
    }
    financial = {
        "status": "PASS",
        "market_as_of_date": "2026-08-28",
        "financial_report_period_watermark": "2026-06-30",
        "releases": {"financial_factor_release_id": "FMDL3CB_TEST"},
        "trade_authority": "NONE",
    }
    cohort = {
        "universe_symbol_count": 110,
        "price_eligible_symbol_count": 100,
        "source_confirmed_suspended_unpriced_count": 10,
    }
    cap_release = {
        "release_id": "FMDL3DB_TEST",
        "source_release": {"as_of_date": "2026-08-28"},
        "metrics": cohort,
    }
    cap_decision = {
        "status": "FMDL3DB_EFFECTIVE_SHARE_COUNT_AND_CAPITALIZATION_ENGINE_ACCEPTED",
        "trade_authority": "NONE",
        "metrics": cohort,
    }
    valuation_release = {"release_id": "FMDL3DC_TEST"}
    valuation_decision = {
        "status": "FMDL3DC_VALUATION_ENGINE_CURRENT_ACCEPTED",
        "trade_authority": "NONE",
        "metrics": {
            "market_as_of_date": "2026-08-28",
            "factor_engine_release_id": "FMDL3CB_TEST",
            "future_selected_denominator_count": 0,
            "price_eligible_symbol_count": 100,
            "source_confirmed_suspended_unpriced_count": 10,
            "metric_valid_counts": {
                "VAL_EV_SALES_TTM": 100,
                "VAL_EV_OPERATING_INCOME_TTM": 50,
            },
        },
    }
    return market, financial, cap_release, cap_decision, valuation_release, valuation_decision


def test_occ_r2b2_summary_requires_exact_market_financial_lineage_and_ev_restoration():
    payloads = _valid_payloads()
    summary = build_summary(
        market_context=payloads[0],
        financial_context=payloads[1],
        capitalization_release=payloads[2],
        capitalization_decision=payloads[3],
        valuation_release=payloads[4],
        valuation_decision=payloads[5],
        market_source_branch="market-branch",
        market_source_commit="market-commit",
        financial_source_branch="financial-branch",
        financial_source_commit="financial-commit",
    )
    assert summary["status"] == "PASS"
    assert summary["financial_event_propagation"] == "COMPLETE"
    assert summary["financial_report_period_watermark"] == "2026-06-30"
    assert summary["hard_failures"] == []
    assert summary["checks"]["ZERO_FUTURE_SELECTED_DENOMINATOR"]
    assert summary["checks"]["EV_SALES_RESTORED"]
    assert summary["checks"]["EV_OPERATING_INCOME_RESTORED"]
    assert summary["trade_authority"] == "NONE"


def test_occ_r2b2_summary_fails_closed_on_future_denominator():
    payloads = list(_valid_payloads())
    payloads[5]["metrics"]["future_selected_denominator_count"] = 1
    summary = build_summary(
        market_context=payloads[0],
        financial_context=payloads[1],
        capitalization_release=payloads[2],
        capitalization_decision=payloads[3],
        valuation_release=payloads[4],
        valuation_decision=payloads[5],
        market_source_branch="market-branch",
        market_source_commit="market-commit",
        financial_source_branch="financial-branch",
        financial_source_commit="financial-commit",
    )
    assert summary["status"] == "FAIL"
    assert summary["financial_event_propagation"] == "INCOMPLETE"
    assert "ZERO_FUTURE_SELECTED_DENOMINATOR" in summary["hard_failures"]


def test_occ_r2b2_workflow_is_governed_and_does_not_reopen_methodology():
    text = (
        ROOT
        / ".github/workflows/occ-r2b2-capitalization-valuation-rebuild.yml"
    ).read_text(encoding="utf-8")
    assert 'shard_id: ["00","01","02","03","04","05","06","07","08","09","10","11","12","13","14","15"]' in text
    assert "operating_current/domains/A_SHARE_FULL_MARKET.json" in text
    assert "operating_current/domains/FINANCIAL_STATEMENT_CONTEXT.json" in text
    assert "run_fmdl3db_shard" in text
    assert "aggregate_fmdl3db" in text
    assert "run_fmdl3dc_valuation_engine" in text
    assert "summarize_occ_r2b2_valuation_context" in text
    assert "--domain FINANCIAL_VALUATION_CONTEXT" in text
    assert "financial_event_propagation=COMPLETE" in text
    assert "git push origin HEAD:main" not in text
    assert "TRADE_AUTHORITY: NONE" in text
    assert "workflow_run:" in text
    assert '"OCC-R2B1 Financial Baseline Rebuild"' in text
    assert "github.event.workflow_run.conclusion == 'success'" in text


def test_occ_r2b2_push_does_not_race_the_r2b1_handoff():
    text = (
        ROOT
        / ".github/workflows/occ-r2b2-capitalization-valuation-rebuild.yml"
    ).read_text(encoding="utf-8")
    push_block = text.split("  push:", 1)[1].split("  workflow_dispatch:", 1)[0]
    assert ".github/workflows/occ-r2b2-capitalization-valuation-rebuild.yml" not in push_block
    assert "tests/test_occ_r2b2_workflow_contract.py" not in push_block

def test_r2b2_summary_fails_closed_on_population_drift():
    payloads = list(_valid_payloads())
    payloads[5]["metrics"]["price_eligible_symbol_count"] = 99
    summary = build_summary(
        market_context=payloads[0],
        financial_context=payloads[1],
        capitalization_release=payloads[2],
        capitalization_decision=payloads[3],
        valuation_release=payloads[4],
        valuation_decision=payloads[5],
        market_source_branch="market-branch",
        market_source_commit="market-commit",
        financial_source_branch="financial-branch",
        financial_source_commit="financial-commit",
    )
    assert summary["status"] == "FAIL"
    assert "CAPITALIZATION_ELIGIBILITY_COHORT_RECONCILED" in summary["hard_failures"]

def test_r2b2_allows_certified_quarterly_financial_snapshot_before_later_market_session():
    payloads = list(_valid_payloads())
    # A certified August 28 financial baseline legitimately prices at September 2 close.
    payloads[0]["data_watermark"] = "2026-09-02"
    payloads[2]["source_release"]["as_of_date"] = "2026-09-02"
    payloads[5]["metrics"]["market_as_of_date"] = "2026-09-02"
    summary = build_summary(
        market_context=payloads[0], financial_context=payloads[1],
        capitalization_release=payloads[2], capitalization_decision=payloads[3],
        valuation_release=payloads[4], valuation_decision=payloads[5],
        market_source_branch="market-branch", market_source_commit="market-commit",
        financial_source_branch="financial-branch", financial_source_commit="financial-commit",
    )
    assert summary["status"] == "PASS"
    assert summary["financial_baseline_as_of_date"] == "2026-08-28"
    assert summary["market_as_of_date"] == "2026-09-02"
    assert summary["checks"]["MARKET_FINANCIAL_PIT_SEQUENCE"]


def test_r2b2_rejects_financial_snapshot_later_than_market_session():
    payloads = list(_valid_payloads())
    payloads[1]["market_as_of_date"] = "2026-09-03"
    summary = build_summary(
        market_context=payloads[0], financial_context=payloads[1],
        capitalization_release=payloads[2], capitalization_decision=payloads[3],
        valuation_release=payloads[4], valuation_decision=payloads[5],
        market_source_branch="market-branch", market_source_commit="market-commit",
        financial_source_branch="financial-branch", financial_source_commit="financial-commit",
    )
    assert summary["status"] == "FAIL"
    assert "MARKET_FINANCIAL_PIT_SEQUENCE" in summary["hard_failures"]


def test_exact_market_callback_deduplicates_only_same_session_and_financial_identity():
    from scripts.occ_r2_exact_handoff import already_accepted
    market = {"status": "PASS", "trade_authority": "NONE", "data_watermark": "2026-11-30"}
    financial = {"status": "PASS", "trade_authority": "NONE",
                 "qc_status": "PASS_FINANCIAL_BASELINE_REBUILT",
                 "data_watermark": "2026-11-10", "source_commit_sha": "financial-a"}
    exact = {"status": "PASS", "trade_authority": "NONE",
             "qc_status": "PASS_EXACT_VALUATION_REBUILT", "hard_failures": [],
             "financial_event_propagation": "COMPLETE",
             "market_as_of_date": "2026-11-30",
             "financial_baseline_as_of_date": "2026-11-10",
             "source_lineage": {"financial_source_commit": "financial-a"}}
    assert already_accepted(market, financial, exact)
    assert not already_accepted({**market, "data_watermark": "2026-12-01"}, financial, exact)
    assert not already_accepted(market, {**financial, "source_commit_sha": "financial-b"}, exact)
    import pytest
    with pytest.raises(ValueError, match="WATERMARK_REGRESSION"):
        already_accepted({**market, "data_watermark": "2026-11-27"}, financial, exact)
    with pytest.raises(ValueError, match="INVALID_PRIOR_RELEASE"):
        already_accepted(market, financial, {**exact, "financial_event_propagation": "INCOMPLETE"})


def test_exact_market_callback_is_governed_and_legacy_does_not_rebuild():
    exact = (ROOT / ".github/workflows/occ-r2b2-capitalization-valuation-rebuild.yml").read_text(encoding="utf-8")
    legacy = (ROOT / ".github/workflows/occ-r2a-financial-valuation-live.yml").read_text(encoding="utf-8")
    assert '"FMDL Daily A-share Governed Production"' in exact
    assert "PASS_CHAIN_COHERENT" in exact
    assert "github.event.workflow_run.head_branch == 'main'" in exact
    assert "github.event.workflow_run.event != 'pull_request'" in exact
    assert exact.count("needs.preflight.outputs.rebuild_required == 'true'") == 2
    assert "scripts.occ_r2_exact_handoff" in exact
    assert "NO_OP: exact valuation already accepted" in exact
    assert "DELEGATED_TO_EXISTING_R2B2_MARKET_CALLBACK" in legacy
    for step in (
        "Restore accepted latest completed-session market input",
        "Build independent market-driven valuation candidate",
        "Independently validate valuation candidate",
        "Materialize governed local Current",
        "Publish governed result branch and Operating Current",
    ):
        assert f"      - name: {step}\n        if: steps.exact_route.outputs.legacy_required == 'true'" in legacy
    assert "      - name: Record R2A boundary\n        if: always() && steps.exact_route.outputs.legacy_required == 'true'" in legacy
    assert "EXACT_FINANCIAL_DENOMINATOR_DOWNGRADE" in (ROOT / "automation/operating_current/publish_operating_current.py").read_text(encoding="utf-8")
