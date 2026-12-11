"""Stock-page completions count at the release gate (Kenny, 2026-10-09).

Every test writes to a temporary completion log through the environment
variable the app and the gate both read, never to the real data/user log.
"""

from pathlib import Path
from types import SimpleNamespace

import pytest

import engine.inventory_parser as inventory_parser
from engine.inventory_completions import (
    COMPLETION_CLEARABLE_HOLDS,
    COMPLETION_HOLD_DISPOSITIONS,
    FALSE_ACTION_AUTHORITY,
    STOCK_PAGE_ENTRY_INCOMPLETE,
    completion_clears_execution_hold,
    inventory_completion_requirements,
    record_inventory_completion,
)
from engine.inventory_parser import is_user_compounding_held, materialize_current_inventory
from engine.pipeline.formula_state import build_formula_state
from engine.pipeline.gates import _stock_issue_data_request
from engine.pipeline.preflight import (
    build_formula_dose_receipt,
    resolve_inventory_stock_contract,
    run_release_preflight,
)
from tests.reheld_overlay import use_overlay_without


@pytest.fixture
def completion_log(tmp_path, monkeypatch):
    path = tmp_path / "inventory-completions.jsonl"
    monkeypatch.setenv("PERFUME_INVENTORY_COMPLETION_PATH", str(path))
    return path


@pytest.fixture
def held_examples(monkeypatch, tmp_path):
    """Re-hold the bottles Kenny's 28 Oct 2026 answers cleared, as live examples of each hold class.

    Glycolierral and Aldehyde C-8 Octanal were intake-held (PW-030, PW-016) until his "neat"
    (STK-221, STK-220); Aldehyde C10 10% and Apritone 10% were V5 rows with no basis or carrier
    until "I have both" and his w/w-in-DPG rule (STK-224, STK-226). Cedarwood EO (China) held on its
    unresolved species until his closest-identity rule (STK-229).
    """
    use_overlay_without(
        monkeypatch,
        tmp_path,
        {
            "INV-USER-20261014-STK-220": "INV-USER-20261007-PW-016",
            "INV-USER-20261014-STK-221": "INV-USER-20261007-PW-030",
            "INV-USER-20261014-STK-224": None,
            "INV-USER-20261014-STK-226": None,
            "INV-USER-20261014-STK-229": None,
        },
    )


def _stock(materialized, identity: str, stock_id: str = ""):
    return next(
        stock
        for stock in materialized.stocks
        if stock.identity_name == identity and (not stock_id or stock.stock_id == stock_id)
    )


def _complete(identity: str, key: str, *, held: bool = False, **overrides):
    """Complete the identity's first stock (its first held stock when ``held``)."""
    baseline = materialize_current_inventory()
    stock = next(
        stock
        for stock in baseline.stocks
        if stock.identity_name == identity and not (held and stock.execution_ready)
    )
    command = {
        "stock_id": stock.stock_id,
        "expected_effective_inventory_sha256": baseline.effective_inventory_sha256,
        "idempotency_key": key,
        "fraction_decimal": "1",
        "fraction_basis": "neat",
        "carrier": "",
        "physical_form": "liquid",
        "possession_confirmed": True,
        "homogeneity": "NOT_APPLICABLE",
        "final_fraction_known": True,
        "source_kind": "SUPPLIER_LABEL",
        "user_note": "",
        **overrides,
    }
    receipt, completed = record_inventory_completion(**command)
    return receipt, _stock(completed, identity, stock.stock_id)


def _stock_issue_reasons(material: str, fraction: float) -> list[str]:
    check = resolve_inventory_stock_contract(
        {"ingredients_ul": {material: 100.0}, "dilutions": {material: fraction}}
    )
    return [issue["reason"] for issue in check.data["issues"]]


def test_identity_only_intake_completed_on_stock_page_passes_preflight(completion_log, held_examples) -> None:
    # Glycolierral as it was held at intake (STOCK_INTAKE_IDENTITY_ONLY) before Kenny's "neat" on
    # 28 Oct 2026 (see held_examples). Manzanate, the earlier example, left its hold on 25 Oct 2026.
    assert _stock_issue_reasons("Glycolierral", 1.0) == ["inventory_stock_non_executable"]

    receipt, stock = _complete("Glycolierral", "glycolierral-neat")

    assert stock.execution_ready is True
    assert stock.execution_hold_reason == ""
    assert all(receipt[field] is False for field in FALSE_ACTION_AUTHORITY)
    check = resolve_inventory_stock_contract(
        {"ingredients_ul": {"Glycolierral": 100.0}, "dilutions": {"Glycolierral": 1.0}}
    )
    assert check.data["issues"] == []
    (matched,) = check.data["matched_stocks"]
    assert matched["stock_facts_source"]["kind"] == "LAB_STOCK_PAGE_COMPLETION"
    assert matched["stock_facts_source"]["event_sha256"] == receipt["event_sha256"]


def test_completion_with_unspecified_basis_leaves_stock_held(completion_log, held_examples) -> None:
    _receipt, stock = _complete(
        "Glycolierral",
        "glycolierral-unspecified",
        fraction_decimal="0.1",
        fraction_basis="unspecified",
        carrier="DPG",
        physical_form="solution",
        homogeneity="HOMOGENEOUS",
    )

    assert stock.design_ready is False
    assert stock.execution_ready is False
    assert stock.execution_hold_reason == "STOCK_PAGE_ENTRY_INCOMPLETE|STOCK_INTAKE_IDENTITY_ONLY"
    assert _stock_issue_reasons("Glycolierral", 0.1) == ["inventory_stock_non_executable"]


def test_lot_receipt_hold_clears_with_a_complete_stock_page_entry(completion_log, held_examples) -> None:
    # AGENTS.md RULE 6: a lot or label receipt is not needed to compute a formula.
    # Cedrat FCF was the example until Kenny cleared its hold on 2026-10-15, then Ethyl Linalool
    # until his "Clear on order evidence" card on 2026-10-28 cleared every lot/receipt hold.
    # Aldehyde C-8 Octanal's intake-only hold (re-held here) is the same kind of paperwork hold.
    # Linalool Oxide was cleared by the same card and stays owned; Ethyl Linalool was used up
    # on 2026-12-11 (STK-210).
    assert _stock_issue_reasons("Linalool Oxide", 1.0) == []
    assert _stock_issue_reasons("Aldehyde C-8 Octanal", 1.0) == ["inventory_stock_non_executable"]

    _receipt, stock = _complete("Aldehyde C-8 Octanal", "octanal-neat")

    assert stock.design_ready is True
    assert stock.execution_ready is True
    assert stock.execution_hold_reason == ""
    assert _stock_issue_reasons("Aldehyde C-8 Octanal", 1.0) == []


def test_unnamed_hold_clears_only_when_basis_or_carrier_was_missing(completion_log, held_examples) -> None:
    # Cedarwood EO (China) already had neat facts; its hold is the unresolved species.
    _receipt, cedarwood = _complete(
        "Cedarwood EO (China; species unspecified)", "cedarwood-china-neat"
    )
    assert cedarwood.design_ready is True
    assert cedarwood.execution_ready is False

    # Aldehyde C10's unnamed hold is only its unstated basis and carrier.
    _receipt, c10 = _complete("Aldehyde C10", "aldehyde-c10-10-dpg", held=True, **_TEN_PERCENT_DPG)
    assert c10.execution_ready is True
    assert _stock_issue_reasons("Aldehyde C10", 0.1) == []


_TEN_PERCENT_DPG = {
    "fraction_decimal": "0.1",
    "fraction_basis": "mass_fraction",
    "carrier": "DPG",
    "physical_form": "solution",
    "homogeneity": "HOMOGENEOUS",
    "source_kind": "USER_LABEL_OR_RECIPE",
}


# Aldehyde C16 EMPG left this list on 2026-10-28: Kenny confirmed it is its own bottle (v26 STK-194).
@pytest.mark.parametrize("identity", ["Apritone"])
def test_identity_kept_separate_row_stays_held_after_a_complete_entry(completion_log, held_examples, identity) -> None:
    # Their V5 rows read "IDENTITY KEPT SEPARATE": the carrier is missing too,
    # but the form's strength, basis and carrier do not settle which product it is.
    _receipt, stock = _complete(identity, f"{identity}-10-dpg", held=True, **_TEN_PERCENT_DPG)
    assert stock.design_ready is True
    assert stock.execution_ready is False
    assert completion_clears_execution_hold(stock) is False
    assert _stock_issue_reasons(identity, 0.1) == ["inventory_stock_metadata_incomplete"]


def test_incomplete_entry_on_a_ready_stock_holds_it_until_a_complete_entry(completion_log) -> None:
    assert _stock_issue_reasons("Hedione", 1.0) == []
    _receipt, hedione = _complete(
        "Hedione",
        "hedione-incomplete",
        fraction_decimal="0.1",
        fraction_basis="unspecified",
        carrier="",
        physical_form="liquid",
        possession_confirmed=False,
        homogeneity="UNKNOWN",
    )
    assert hedione.design_ready is False
    assert hedione.execution_ready is False
    assert hedione.execution_hold_reason == STOCK_PAGE_ENTRY_INCOMPLETE
    assert _stock_issue_reasons("Hedione", 0.1) == ["inventory_stock_non_executable"]
    check = resolve_inventory_stock_contract(
        {"ingredients_ul": {"Hedione": 100.0}, "dilutions": {"Hedione": 0.1}}
    )
    issue = check.data["issues"][0]
    assert issue["stock_page_entry_clears"] is True
    assert "Lab app's Stock page" in _stock_issue_data_request(issue)

    _receipt, hedione = _complete("Hedione", "hedione-complete-neat")
    assert hedione.execution_ready is True
    assert hedione.execution_hold_reason == ""
    assert _stock_issue_reasons("Hedione", 1.0) == []


def test_complete_entry_that_changes_the_strength_wins_and_shows_the_authority(completion_log) -> None:
    _receipt, hedione = _complete("Hedione", "hedione-50-dpg", **{**_TEN_PERCENT_DPG, "fraction_decimal": "0.5"})
    assert hedione.execution_ready is True
    assert hedione.dilution == 0.5
    check = resolve_inventory_stock_contract(
        {"ingredients_ul": {"Hedione": 100.0}, "dilutions": {"Hedione": 0.5}}
    )
    assert check.data["issues"] == []
    (matched,) = check.data["matched_stocks"]
    assert matched["stock_facts_source"]["kind"] == "LAB_STOCK_PAGE_COMPLETION"
    assert matched["authority_facts_differ"] == {
        "dilution": 1.0,
        "fraction_basis": "neat",
        "carrier": "",
    }


def test_complete_entry_that_only_fills_gaps_reports_no_disagreement(completion_log, held_examples) -> None:
    _receipt, c10 = _complete("Aldehyde C10", "aldehyde-c10-gap-fill", held=True, **_TEN_PERCENT_DPG)
    assert c10.authority_facts_differ == ()


def test_release_gate_warns_when_a_stock_page_entry_overrides_the_authority(completion_log) -> None:
    # RULE 0 (review finding S2): the entry wins, but the gate says so.
    _complete("Hedione", "hedione-50-dpg-warn", **{**_TEN_PERCENT_DPG, "fraction_decimal": "0.5"})
    formula = {"ingredients_ul": {"Hedione": 100.0}, "dilutions": {"Hedione": 0.5}}
    contract = resolve_inventory_stock_contract(formula)
    assert contract.status == "PASS"
    assert build_formula_dose_receipt(formula, contract).status == "BOUND"

    state = build_formula_state(formula["ingredients_ul"], formula["dilutions"], batch_volume_ml=30.0)
    report = run_release_preflight(formula, state, stock_contract=contract)
    checks = {check.name: check for check in report.checks}
    assert checks["inventory_stock_contract"].status == "PASS"
    warning = checks["stock_authority_disagreement"]
    assert warning.status == "WARN"
    # The stock record keeps the carrier lower-cased ("dpg").
    assert (
        "hedione: stock page says 50% w/w in dpg, workbook/overlay says neat"
        in warning.detail.casefold()
    )
    assert warning.detail in report.warnings
    (disagreement,) = warning.data["disagreements"]
    assert disagreement["text"] == "Differs from the workbook: workbook says neat"


def _held(reason: str, **extra):
    return SimpleNamespace(execution_hold_reason=reason, row_unresolved_tokens="", **extra)


def test_mixed_clearable_and_non_clearable_holds_are_kept() -> None:
    assert completion_clears_execution_hold(_held("STOCK_INTAKE_IDENTITY_ONLY|BOTTLE_LOT_AND_LABEL_RECEIPT_MISSING"))
    assert not completion_clears_execution_hold(_held("STOCK_INTAKE_IDENTITY_ONLY|USER_COMPOUNDING_HOLD"))
    assert not completion_clears_execution_hold(
        _held("TINCTURE_PERCENTAGE_BASIS_AND_EXTRACTED_SOLIDS_UNSPECIFIED|FRACTION_BASIS_UNSPECIFIED")
    )


def test_tincture_safeguard_applies_within_a_combined_hold_reason() -> None:
    stock = _held(
        "FINAL_DISSOLVED_FRACTION_UNMEASURED|BOTTLE_LOT_AND_LABEL_RECEIPT_MISSING",
        execution_ready=False,
        design_ready=None,
        design_hold_reason="",
        dilution=0.2,
        fraction_basis="mass_fraction",
        carrier="ethanol",
        physical_form="liquid",
    )
    assert "final_usable_fraction_confirmation" in inventory_completion_requirements(stock)


def test_user_compounding_hold_still_applies_after_a_completion(completion_log, monkeypatch) -> None:
    # Kenny lifted the live Orris Liquid hold on 2026-10-08 (PR #33); the hold
    # mechanism is still exercised against the 2026-10-05 hold record.
    monkeypatch.setattr(
        inventory_parser,
        "USER_COMPOUNDING_HOLDS_PATH",
        Path(__file__).parent / "fixtures" / "orris_liquid_hold_20261005.json",
    )
    _receipt, orris = _complete(
        "Orris Liquid",
        "orris-liquid-details",
        fraction_decimal="0.09",
        fraction_basis="mass_fraction",
        carrier="DEP",
        physical_form="solution",
        homogeneity="HOMOGENEOUS",
        source_kind="USER_LABEL_OR_RECIPE",
    )

    assert orris.execution_ready is False
    assert is_user_compounding_held(orris)
    assert _stock_issue_reasons("Orris Liquid", 0.09) == ["inventory_stock_non_executable"]


def test_every_current_hold_reason_has_a_disposition(completion_log) -> None:
    reasons = {
        reason
        for stock in materialize_current_inventory().stocks
        if not stock.execution_ready
        for reason in (stock.execution_hold_reason.split("|") or [""])
    }
    assert reasons <= set(COMPLETION_HOLD_DISPOSITIONS)
    assert "USER_COMPOUNDING_HOLD" not in COMPLETION_CLEARABLE_HOLDS


def test_hold_text_for_clearable_reasons_points_to_the_stock_page() -> None:
    issue = {
        "reason": "inventory_stock_non_executable",
        "execution_holds": ["STOCK_INTAKE_IDENTITY_ONLY"],
        "stock_page_entry_clears": True,
        "fraction_matches_formula": True,
    }
    request = _stock_issue_data_request(issue)
    assert request == "on the Lab app's Stock page, fill in the strength, basis and carrier"
    kept = _stock_issue_data_request(
        {
            **issue,
            "execution_holds": [
                "STOCK_INTAKE_IDENTITY_ONLY",
                "TINCTURE_PERCENTAGE_BASIS_AND_EXTRACTED_SOLIDS_UNSPECIFIED",
            ],
            "stock_page_entry_clears": False,
        }
    )
    assert "Stock page" not in kept
    assert kept.endswith("record the tincture percentage basis and extracted solids")


def test_hold_text_for_an_unclearable_unnamed_hold_does_not_name_the_stock_page(
    completion_log, held_examples
) -> None:
    # Cedarwood EO (China)'s hold is its unresolved species, not a form field.
    check = resolve_inventory_stock_contract(
        {
            "ingredients_ul": {"Cedarwood EO (China; species unspecified)": 100.0},
            "dilutions": {"Cedarwood EO (China; species unspecified)": 1.0},
        }
    )
    (issue,) = check.data["issues"]
    assert issue["stock_page_entry_clears"] is False
    assert "Stock page" not in str(_stock_issue_data_request(issue))


@pytest.mark.parametrize(
    "holds",
    [
        ["PREPARED_DILUTION_PARENT_HELD"],
        ["PREPARED_DILUTION_PARENT_HELD|STOCK_INTAKE_IDENTITY_ONLY"],
    ],
)
def test_prepared_dilution_with_a_held_parent_gets_a_data_request(holds) -> None:
    request = _stock_issue_data_request(
        {
            "reason": "inventory_stock_non_executable",
            "execution_holds": holds,
            "stock_page_entry_clears": False,
            "fraction_matches_formula": True,
        }
    )
    assert request is not None
    assert "resolve that parent bottle first" in request
    if "|" in holds[0]:
        assert "record the strength, concentration basis and carrier" in request
