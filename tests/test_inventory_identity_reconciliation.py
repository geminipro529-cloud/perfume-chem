from __future__ import annotations

import json
from pathlib import Path

import pytest

from engine.data_spine.loader import load_registry
from engine.inventory_parser import (
    AIMI_IDENTITY_USER_INVENTORY_AUTHORITY,
    AIMI_IDENTITY_USER_INVENTORY_OVERLAY_SHA256,
    BASE_USER_INVENTORY_OVERLAY_PATH,
    BASE_USER_INVENTORY_TEXT_SHA256,
    BASE_USER_INVENTORY_TEXT_SIZE_BYTES,
    CURRENT_INVENTORY_AUTHORITY,
    CURRENT_INVENTORY_SNAPSHOT_SHA256,
    CURRENT_INVENTORY_WORKBOOK_SHA256,
    CURRENT_USER_INVENTORY_AUTHORITY,
    CURRENT_USER_INVENTORY_OVERLAY_SHA256,
    NEW_STOCK_20261013_USER_INVENTORY_OVERLAY_SHA256,
    PW_RECEIVED_USER_INVENTORY_OVERLAY_SHA256,
    TOBACCO_DBCA_USER_INVENTORY_AUTHORITY,
    load_current_user_inventory_overlay,
    materialize_current_inventory,
    parse_current_inventory,
    parse_inventory,
)
from engine.name_utils import names_match
from engine.optimizer.gate_aware import _inventory_stock_dilutions
from engine.pipeline.preflight import _dilution_consistency_check
from tests.reheld_overlay import neat_ambrettolide_still_owned  # noqa: F401 (fixture)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RECONCILIATION_PATH = (
    PROJECT_ROOT / "data" / "governance" / "inventory_identity_reconciliation_20260809.json"
)

RESOLVED_LABELS = {
    "Hexyl Acetate 1%": "Hexyl Acetate",
    "Helional 10% v/v": "Helional",
    "PADMA": "Phenyl Acetaldehyde Dimethyl Acetal (padma)",
    "Cinnamyl alcohol 50% in DPG": "Cinnamyl Alcohol",
    "p-Cresyl Methyl Ether (PCME)": "Para-Cresyl Methyl Ether",
    "Cypress EO": "Cypress Essential Oil",
    "Cabreuva EO": "Cabreuva Essential Oil",
    "Anisaldehyde 10%": "Anisaldehyde",
    "Ethyl Maltol 1%": "Ethyl Maltol",
    "Vietnamese Benzoin Styrax Tonkinensis resin ethanol tincture": (
        "Vietnamese Benzoin Styrax Tonkinensis Tincture 20%"
    ),
    "Turkish Storax Liquidambar Orientalis resin ethanol tincture": (
        "Turkish Storax Tincture 20%"
    ),
    "Aldehyde C-18": "Aldehyde C-18 Gamma Nonalactone",
    "Caraway Seed Oil": "Caraway Seed Essential Oil",
}
UNKNOWN_LABELS = {"Tuberose Base"}
INHERITED_USER_AUTHORITY = "USER_CURRENT_PHYSICAL_INVENTORY_AUTHORITY_20260907"


def _manifest() -> dict[str, object]:
    return json.loads(RECONCILIATION_PATH.read_text(encoding="utf-8"))


def test_reconciliation_manifest_closes_every_original_gap_explicitly() -> None:
    payload = _manifest()
    entries = payload["entries"]
    by_label = {entry["inventory_label"]: entry for entry in entries}

    assert payload["schema_version"] == 1
    assert payload["authority"] == "IDENTITY_LABEL_ONLY"
    assert set(by_label) == set(RESOLVED_LABELS) | UNKNOWN_LABELS
    assert payload["summary"] == {
        "owned_inventory_records": 235,
        "original_exact_registry_matches": 221,
        "original_gaps": 14,
        "resolved": 13,
        "unknown": 1,
    }

    for label, canonical_name in RESOLVED_LABELS.items():
        entry = by_label[label]
        assert entry["status"] == "RESOLVED"
        assert entry["canonical_name"] == canonical_name
        assert entry["decision_basis"]

    for label in UNKNOWN_LABELS:
        entry = by_label[label]
        assert entry["status"] == "UNKNOWN"
        assert entry["canonical_name"] is None
        assert entry["decision_basis"]


def test_resolved_inventory_labels_are_exact_data_spine_aliases() -> None:
    registry = load_registry()
    for label, canonical_name in RESOLVED_LABELS.items():
        # These are archived label witnesses, not today's physical stock list.
        assert label in {row["inventory_label"] for row in _manifest()["entries"]}
        material = registry.get(label)
        if "resin ethanol tincture" in label:
            # Those former 20% identities were retired, not renamed to the new
            # physical tinctures. Keep the August decision only in its archive.
            assert material is None
            continue
        assert material is not None
        assert material.canonical_name == canonical_name


def test_ambiguous_tuberose_trade_base_remains_unresolved() -> None:
    registry = load_registry()

    assert registry.get("Tuberose Base") is None
    assert registry.get("Tuberlia Base") is not None


def _stocks_for(identity: str):
    return [
        record
        for record in materialize_current_inventory().stocks
        if record.identity_name.casefold() == identity.casefold()
    ]


def _requirements_for(identity: str):
    return [
        record
        for record in materialize_current_inventory().requirements
        if record.identity_name.casefold() == identity.casefold()
    ]


def test_v5_current_inventory_master_is_the_pinned_physical_authority() -> None:
    materialized = materialize_current_inventory()

    assert materialized.source_workbook_sha256 == CURRENT_INVENTORY_WORKBOOK_SHA256
    assert materialized.snapshot_sha256 == CURRENT_INVENTORY_SNAPSHOT_SHA256
    assert materialized.overlay_sha256 == CURRENT_USER_INVENTORY_OVERLAY_SHA256
    assert len(materialized.requirements) == 280
    assert materialized.stocks
    assert {record.authority for record in materialized.stocks} == {
        CURRENT_INVENTORY_AUTHORITY,
        CURRENT_USER_INVENTORY_AUTHORITY,
        "USER_CURRENT_PHYSICAL_INVENTORY_AUTHORITY_20260907",
        "USER_CURRENT_PHYSICAL_INVENTORY_AUTHORITY_20260910",
        "USER_CURRENT_PHYSICAL_INVENTORY_AUTHORITY_20260903",
        "USER_CURRENT_PHYSICAL_INVENTORY_AUTHORITY_20260915",
        "USER_CURRENT_PHYSICAL_INVENTORY_AUTHORITY_20260924",
        AIMI_IDENTITY_USER_INVENTORY_AUTHORITY,
        # 20261007 (PerfumersWorld intake) has no live stock since 28 Oct 2026: every held
        # bottle in it was re-recorded in the v26 overlay (STK-208 to STK-223).
        "USER_CURRENT_PHYSICAL_INVENTORY_AUTHORITY_20261008",
        "USER_CURRENT_PHYSICAL_INVENTORY_AUTHORITY_20261009",
        "USER_CURRENT_PHYSICAL_INVENTORY_AUTHORITY_20261013",
        "USER_CURRENT_PHYSICAL_INVENTORY_AUTHORITY_20261014",
    }


def test_v5_javanol_and_user_overlay_alpha_irone_never_promote_wrong_stock() -> None:
    javanol = _stocks_for("Javanol")
    alpha = _stocks_for("Alpha Irone")

    # Kenny, 15 Oct 2026: "Javanol has both neat and 20%". The neat bottle comes
    # only from his overlay record (STK-028), never from the V5 "not confirmed" row.
    assert sorted(stock.dilution for stock in javanol) == pytest.approx([0.20, 1.0])
    twenty = next(stock for stock in javanol if stock.dilution == pytest.approx(0.20))
    neat = next(stock for stock in javanol if stock.dilution == pytest.approx(1.0))
    assert (twenty.carrier, twenty.execution_ready) == ("dpg", True)
    assert (neat.fraction_basis, neat.execution_ready) == ("neat", True)
    assert neat.authority == "USER_CURRENT_PHYSICAL_INVENTORY_AUTHORITY_20261014"
    # Kenny, 16 Oct 2026: "Add Alpha Irone 5% in IPM to inventory", then "25", "not 5".
    # The 25% IPM bottle (STK-117) sits beside the 10% DEP stock; neither replaces the other.
    assert sorted(stock.dilution for stock in alpha) == pytest.approx([0.10, 0.25])
    ten = next(stock for stock in alpha if stock.dilution == pytest.approx(0.10))
    twenty_five = next(stock for stock in alpha if stock.dilution == pytest.approx(0.25))
    assert (ten.fraction_basis, ten.carrier) == ("mass_fraction", "dep")
    assert (twenty_five.fraction_basis, twenty_five.carrier) == ("mass_fraction", "ipm")
    assert any(
        row.requested_fraction == pytest.approx(1.0) and row.disposition == "OWNED"
        for row in _requirements_for("Javanol")
    )
    alpha_requirements = _requirements_for("Alpha Irone")
    assert any(
        row.requested_fraction == pytest.approx(0.10) and row.disposition == "OWNED"
        for row in alpha_requirements
    )
    assert any(
        row.requested_fraction == pytest.approx(0.30) and row.disposition == "GAP"
        for row in alpha_requirements
    )


def test_user_inventory_overlay_is_parent_pinned_and_non_rebasing() -> None:
    payload = load_current_user_inventory_overlay()

    assert payload["parent"] == {
        "authority": CURRENT_INVENTORY_AUTHORITY,
        "workbook_sha256": CURRENT_INVENTORY_WORKBOOK_SHA256,
        "snapshot_sha256": CURRENT_INVENTORY_SNAPSHOT_SHA256,
    }
    assert payload["policy"]["merge_other_task_branch"] is False
    assert payload["policy"]["formula_rebase_authorized"] is False
    assert payload["policy"]["general_substitution_authorized"] is False
    assert payload["policy"]["preserve_exact_ap_t1_cinnamon_substitution"] is True
    assert payload["policy"]["require_sub_10_ul_working_stock"] is True
    # 2026-10-14: the stock-corrections record (v26) succeeds the 2026-10-13 new-stock one.
    assert payload["predecessor"] == {
        "path": "data/governance/inventory_user_authority_overlay_20261013_pomelo_ginger_lily_exaltolide.json",
        "normalized_text_sha256": NEW_STOCK_20261013_USER_INVENTORY_OVERLAY_SHA256,
    }


def test_historical_base_overlay_keeps_its_original_source_binding() -> None:
    payload = load_current_user_inventory_overlay(BASE_USER_INVENTORY_OVERLAY_PATH)

    assert payload["effective_date"] == "2026-08-28"
    assert payload["source"]["inventory_text_size_bytes"] == (
        BASE_USER_INVENTORY_TEXT_SIZE_BYTES
    )
    assert payload["source"]["inventory_text_sha256"] == (
        BASE_USER_INVENTORY_TEXT_SHA256
    )


@pytest.mark.usefixtures("neat_ambrettolide_still_owned")
def test_dhi_w_w_stocks_are_unique_current_raw_volume_stocks() -> None:
    materialized = materialize_current_inventory()
    by_identity = {}
    for stock in materialized.stocks:
        by_identity.setdefault(stock.identity_name.casefold(), []).append(stock)

    # 2026-10-08: Kenny corrected Ambrettolide to neat; the 2026-09-04
    # 10% w/w in DPG record is superseded by the v21 overlay.
    expected = {
        "ambrettolide": (
            (1.0, "neat", "", (27, 28)),
            TOBACCO_DBCA_USER_INVENTORY_AUTHORITY,
            "inventory:user-20261008:",
        ),
        "tonkarome": (
            (0.20, "mass_fraction", "tec", (264,)),
            INHERITED_USER_AUTHORITY,
            "inventory:user-20260904:",
        ),
    }
    for identity, (signature, authority, stock_prefix) in expected.items():
        stocks = by_identity[identity]
        assert len(stocks) == 1
        stock = stocks[0]
        assert (
            stock.dilution,
            stock.fraction_basis,
            stock.carrier,
            stock.source_rows,
        ) == signature
        assert stock.execution_ready is True
        assert stock.authority == authority
        assert stock.stock_id.startswith(stock_prefix)

    dispositions = {
        row.source_row: row.disposition
        for row in materialized.requirements
        if row.source_row in {27, 28, 264}
    }
    assert dispositions == {27: "OWNED", 28: "OWNED", 264: "OWNED"}


@pytest.mark.usefixtures("neat_ambrettolide_still_owned")
@pytest.mark.parametrize(
    ("material", "fraction", "basis", "carrier", "stock_prefix"),
    [
        ("Ambrettolide", 1.0, "neat", "", "inventory:user-20261008:"),
        ("Tonkarome", 0.20, "mass_fraction", "tec", "inventory:user-20260904:"),
    ],
)
def test_dhi_w_w_stocks_pass_exact_inventory_resolution(
    material: str,
    fraction: float,
    basis: str,
    carrier: str,
    stock_prefix: str,
) -> None:
    formula = {
        "ingredients_ul": {material: 100.0},
        "dilutions": {material: fraction},
        "stock_specs": {
            material: {
                "fraction": fraction,
                "fraction_basis": basis,
                "carrier": carrier,
                "declared": True,
            }
        },
    }

    check = _dilution_consistency_check(formula)

    assert check.status == "PASS"
    spec = check.data["resolved_stock_specs"][material]
    assert spec["fraction_basis"] == basis
    assert spec["carrier"] == carrier
    assert spec["stock_id"].startswith(stock_prefix)


def test_user_inventory_overlay_reconciles_exact_stocks_and_lost_tinctures() -> None:
    materialized = materialize_current_inventory()
    stocks = {record.identity_name.casefold(): record for record in materialized.stocks}

    expected = {
        "ethylene brassylate": (1.0, "neat", ""),
        # 2026-12-11: Amber Xtreme 10% in DEP used up (STK-262); asserted absent below.
        # 2026-10-20: re-issued in the v26 overlay with the PerfumersWorld documents.
        "alpha irone": (0.10, "mass_fraction", "dep"),
        "opoponax resinoid": (0.50, "mass_fraction", "dep"),
        # 2026-10-14: Kenny said Myrrh EO is in DPG (v26 overlay); w/w by default.
        "myrrh eo": (0.50, "mass_fraction", "dpg"),
        # 2026-10-08: Kenny confirmed the Osmanthus dilution is w/w (v22 overlay).
        "osmanthus absolute": (0.10, "mass_fraction", "dpg"),
        # 2026-10-15: Kenny's w/w-in-DPG rule gives the 10% its basis.
        "rose de mai absolute": (0.10, "mass_fraction", "dpg"),
        "clearwood": (1.0, "neat", ""),
        "alpha isomethyl ionone": (1.0, "neat", ""),
        "red mandarin eo": (1.0, "neat", ""),
        "rose essential oil (rosa damascena, india)": (1.0, "neat", ""),
        "benzyl salicylate": (1.0, "neat", ""),
    }
    for identity, (fraction, basis, carrier) in expected.items():
        stock = stocks[identity]
        assert stock.dilution == pytest.approx(fraction)
        assert (stock.fraction_basis, stock.carrier) == (basis, carrier)
        assert stock.authority == (
            AIMI_IDENTITY_USER_INVENTORY_AUTHORITY
            if identity == "alpha isomethyl ionone"
            else TOBACCO_DBCA_USER_INVENTORY_AUTHORITY
            if identity == "osmanthus absolute"
            # 2026-10-28: Opoponax moved to the v26 record STK-207 (his own dilution of PW
            # 2QC00337), which cleared the 24 Sep receipt hold.
            else "USER_CURRENT_PHYSICAL_INVENTORY_AUTHORITY_20261014"
            if identity in {"myrrh eo", "rose de mai absolute", "alpha irone", "opoponax resinoid"}
            else INHERITED_USER_AUTHORITY
        )

    assert "amber xtreme" not in stocks
    assert not any(
        record.identity_name == "Alpha Irone" and record.dilution == pytest.approx(0.30)
        for record in materialized.stocks
    )
    assert not any(
        record.source_rows == (222,) and record.dilution == pytest.approx(0.20)
        for record in materialized.stocks
    )


def test_ambrofix_recovered_bottle_is_historical_not_current_stock() -> None:
    payload = load_current_user_inventory_overlay()
    record = next(
        row for row in payload["retired_records"] if row["record_id"] == "INV-USER-20260829-001"
    )
    mass = record["mass_balance"]

    assert mass == {
        "empty_bottle_g": 11.45,
        "final_bottle_g": 14.09,
        "contents_g": 2.64,
        "added_ethanol_g": 2.0,
        "original_30pct_stock_g": 0.64,
        "ambrofix_g": 0.192,
        "dep_g": 0.448,
        "ethanol_g": 2.0,
        "nominal_whole_bottle_mass_fraction": pytest.approx(0.192 / 2.64),
        "prior_withdrawal": False,
    }
    assert record["stock"]["execution_ready"] is False
    assert record["authority_limits"]["liquid_phase_strength_known"] is False
    assert record["authority_limits"]["active_ul_ppm_oav_math_authorized"] is False
    assert record["authority_limits"]["volume_dose_math_authorized"] is False
    assert record["authority_limits"]["formula_rebase_authorized"] is False

    ambrofix = _stocks_for("Ambrofix")
    assert ambrofix == []
    assert not any(row.dilution == pytest.approx(0.30) for row in ambrofix)

    legacy_all = [row for row in parse_inventory(unique=False) if row.name == "Ambrofix"]
    legacy_available = {
        row.name for row in parse_inventory(unique=False, include_unavailable=False)
    }
    assert len(legacy_all) == 1
    assert legacy_all[0].status == "depleted"
    assert legacy_all[0].execution_ready is False
    assert "Ambrofix" not in legacy_available

    ambrox_super = _stocks_for("Ambrox Super")
    # Crystals, the 25% solution, and Kenny's 10% bottle (21 Oct 2026, STK-146).
    assert len(ambrox_super) == 3
    ten_pct = next(row for row in ambrox_super if row.dilution == pytest.approx(0.10))
    assert ten_pct.stock_id not in {row.stock_id for row in ambrox_super if row is not ten_pct}
    solution = next(row for row in ambrox_super if row.dilution == pytest.approx(0.25))
    crystals = next(row for row in ambrox_super if row.dilution == pytest.approx(1.0))
    assert (crystals.fraction_basis, crystals.carrier) == ("neat", "")
    assert crystals.stock_id != solution.stock_id
    assert crystals.authority == "USER_CURRENT_PHYSICAL_INVENTORY_AUTHORITY_20260924"
    assert solution.fraction_basis == "mass_fraction"
    assert solution.carrier == "dpg + ipm + ethanol"
    assert solution.execution_ready is True
    assert solution.authority == INHERITED_USER_AUTHORITY
    assert solution.source_rows == (30,)
    assert solution.source_ref.endswith("#INV-USER-20260902-002")
    assert not any(row.dilution == pytest.approx(0.33) for row in ambrox_super)
    assert not names_match("Ambrofix", "Ambrox Super")
    assert not names_match("Ambrofix", "Ambrofix Crystals")


@pytest.mark.parametrize("formula_fraction", [0.30, 0.192 / 2.64])
def test_ambrofix_release_preflight_holds_old_and_nominal_bottle_strengths(
    formula_fraction: float,
) -> None:
    formula = {
        "ingredients_ul": {"Ambrofix": 10.0},
        "dilutions": {"Ambrofix": formula_fraction},
        "stock_specs": {
            "Ambrofix": {
                "fraction": formula_fraction,
                "fraction_basis": "mass_fraction",
                "carrier": "dep + ethanol",
                "declared": True,
            }
        },
    }

    check = _dilution_consistency_check(formula)

    assert check.status == "FAIL"
    assert check.data["issues"][0]["reason"] == (
        "inventory_gap" if formula_fraction == 0.30 else "inventory_stock_unavailable"
    )
    assert "Ambrofix" not in check.data["resolved_stock_specs"]


def test_bacdanol_clearwood_and_guaiacwood_current_authority_is_exact() -> None:
    payload = load_current_user_inventory_overlay()
    by_id = {record["record_id"]: record for record in payload["records"]}
    bacdanol_authority = by_id["INV-USER-20260901-001"]
    # 2026-10-14: Kenny put the Guaiacwood EO stock in DPG (v26); the exact
    # 2026-09-01 ethanol + DEP record stays readable as retired history.
    retired = {record["record_id"]: record for record in payload["retired_records"]}
    guaiacwood_authority = retired["INV-USER-20260901-002"]

    assert bacdanol_authority["aliases"] == ["Bacnadol"]
    assert bacdanol_authority["stock"]["fraction"] == pytest.approx(1.0)
    assert bacdanol_authority["stock"]["fraction_basis"] == "neat"
    assert bacdanol_authority["stock"]["carrier"] == ""
    assert bacdanol_authority["stock"]["execution_ready"] is True
    assert bacdanol_authority["stock"]["execution_hold_reason"] == ""
    assert bacdanol_authority["authority_limits"]["formulation_selection_ready"] is True
    assert bacdanol_authority["authority_limits"]["quantitative_dosing_ready"] is True
    assert bacdanol_authority["superseded_declaration"] == {
        "fraction": None,
        "fraction_basis": "unspecified",
        "execution_hold_reason": "STOCK_FRACTION_UNSPECIFIED",
        "recorded_date": "2026-08-29",
    }

    assert guaiacwood_authority["stock"]["fraction"] == pytest.approx(1.0 / 3.0)
    assert guaiacwood_authority["stock"]["fraction_exact"] == "1/3"
    assert guaiacwood_authority["stock"]["fraction_basis"] == "mass_fraction"
    assert guaiacwood_authority["stock"]["carrier"] == "ethanol + dep"
    assert guaiacwood_authority["stock"]["nominal_components"] == [
        {
            "component": "Guaiacwood EO",
            "fraction": 1.0 / 3.0,
            "fraction_exact": "1/3",
            "role": "odorant_active",
        },
        {
            "component": "ethanol",
            "fraction": 1.0 / 3.0,
            "fraction_exact": "1/3",
            "role": "solvent",
        },
        {
            "component": "DEP",
            "fraction": 1.0 / 3.0,
            "fraction_exact": "1/3",
            "role": "carrier",
        },
    ]
    assert guaiacwood_authority["stock"]["nominal_component_fraction_basis"] == (
        "mass_fraction"
    )
    assert guaiacwood_authority["stock"]["nominal_component_total"] == pytest.approx(
        1.0
    )
    assert guaiacwood_authority["stock"]["nominal_unresolved_remainder"] == pytest.approx(
        0.0
    )
    assert guaiacwood_authority["stock"]["execution_ready"] is True
    assert guaiacwood_authority["stock"]["execution_hold_reason"] == ""
    assert guaiacwood_authority["authority_limits"]["carrier_known"] is True
    assert guaiacwood_authority["authority_limits"]["component_total_complete"] is True
    assert guaiacwood_authority["authority_limits"]["formulation_selection_ready"] is True
    assert guaiacwood_authority["authority_limits"]["quantitative_dosing_ready"] is True
    assert guaiacwood_authority["superseded_declaration"] == {
        "fraction": 0.33,
        "fraction_basis": "unspecified",
        "nominal_component_total": 0.99,
        "nominal_unresolved_remainder": 0.01,
        "execution_hold_reason": (
            "FRACTION_BASIS_UNSPECIFIED_AND_NOMINAL_COMPONENT_TOTAL_99_PERCENT"
        ),
        "recorded_date": "2026-08-30",
    }

    bacdanol = _stocks_for("Bacdanol")
    guaiacwood = _stocks_for("Guaiacwood EO")
    clearwood = _stocks_for("Clearwood")
    clearwood_authority = by_id["INV-USER-20260828-009"]
    assert len(bacdanol) == 1
    assert (bacdanol[0].dilution, bacdanol[0].fraction_basis, bacdanol[0].carrier) == (
        1.0,
        "neat",
        "",
    )
    assert bacdanol[0].status == "owned"
    assert bacdanol[0].execution_ready is True
    assert bacdanol[0].execution_hold_reason == ""
    assert len(guaiacwood) == 1
    assert guaiacwood[0].dilution == pytest.approx(1.0 / 3.0)
    assert (guaiacwood[0].fraction_basis, guaiacwood[0].carrier) == (
        "mass_fraction",
        "dpg",
    )
    assert guaiacwood[0].status == "owned"
    assert guaiacwood[0].execution_ready is True
    assert guaiacwood[0].execution_hold_reason == ""
    assert len(clearwood) == 1
    assert clearwood_authority["effective_date"] == "2026-08-29"
    assert clearwood_authority["source_thread_id"] == (
        "01a041bd-477c-75e3-be6b-7e3136bf5990"
    )
    assert clearwood_authority["authority_limits"]["quantitative_dosing_ready"] is True
    assert (clearwood[0].dilution, clearwood[0].fraction_basis, clearwood[0].carrier) == (
        1.0,
        "neat",
        "",
    )
    assert clearwood[0].execution_ready is True

    legacy_available = {
        row.name: row
        for row in parse_inventory(unique=False, include_unavailable=False)
        if row.name in {"Bacdanol", "Clearwood", "Guaiacwood EO"}
    }
    assert set(legacy_available) == {"Bacdanol", "Clearwood", "Guaiacwood EO"}
    assert legacy_available["Bacdanol"].dilution == pytest.approx(1.0)
    assert legacy_available["Bacdanol"].fraction_basis == "neat"
    assert legacy_available["Bacdanol"].execution_ready is True
    assert legacy_available["Guaiacwood EO"].dilution == pytest.approx(1.0 / 3.0)
    assert legacy_available["Guaiacwood EO"].fraction_basis == "mass_fraction"
    assert legacy_available["Guaiacwood EO"].carrier == "ethanol + dep"
    assert legacy_available["Guaiacwood EO"].execution_ready is True
    assert legacy_available["Clearwood"].execution_ready is True
    assert names_match("Bacnadol", "Bacdanol")

    guaiacwood_requirements = _requirements_for("Guaiacwood EO")
    assert any(
        row.source_row == 125
        and row.requested_fraction == pytest.approx(1.0)
        and row.disposition == "OWNED"
        for row in guaiacwood_requirements
    )


@pytest.mark.parametrize(
    ("material", "fraction", "fraction_basis", "carrier"),
    [
        ("Bacnadol", 1.0, "neat", ""),
        ("Guaiacwood EO", 1.0 / 3.0, "mass_fraction", "dpg"),
    ],
)
def test_corrected_wood_stock_authority_supports_quantitative_mass_basis(
    material: str,
    fraction: float,
    fraction_basis: str,
    carrier: str,
) -> None:
    formula = {
        "ingredients_ul": {material: 10.0},
        "dilutions": {material: fraction},
        "stock_specs": {
            material: {
                "fraction": fraction,
                "fraction_basis": fraction_basis,
                "carrier": carrier,
                "declared": True,
            }
        },
    }

    check = _dilution_consistency_check(formula)

    assert check.status == "PASS"
    # 2026-10-14: Kenny said Guaiacwood EO is in DPG (v26 overlay).
    assert check.data["resolved_stock_specs"][material]["inventory_authority"] == (
        "USER_CURRENT_PHYSICAL_INVENTORY_AUTHORITY_20261014"
        if material == "Guaiacwood EO"
        else INHERITED_USER_AUTHORITY
    )


def test_clearwood_neat_current_authority_remains_quantitatively_executable() -> None:
    formula = {
        "ingredients_ul": {"Clearwood": 10.0},
        "dilutions": {"Clearwood": 1.0},
        "stock_specs": {
            "Clearwood": {
                "fraction": 1.0,
                "fraction_basis": "neat",
                "carrier": "",
                "declared": True,
            }
        },
    }

    check = _dilution_consistency_check(formula)

    assert check.status == "PASS"
    assert check.data["resolved_stock_specs"]["Clearwood"]["inventory_authority"] == (
        INHERITED_USER_AUTHORITY
    )

    inferred = _inventory_stock_dilutions(
        ["Bacdanol", "Guaiacwood EO", "Clearwood"],
        {},
    )
    assert inferred == {
        "Bacdanol": 1.0,
        "Guaiacwood EO": pytest.approx(1.0 / 3.0),
        "Clearwood": 1.0,
    }
    myrrh_resinoid = _requirements_for("Myrrh Resinoid")
    assert myrrh_resinoid and all(row.disposition == "GAP" for row in myrrh_resinoid)


def test_legacy_inventory_text_matches_user_overlay_availability() -> None:
    available = {
        record.identity_name: record
        for record in parse_inventory(unique=False, include_unavailable=False)
    }

    assert available["Alpha Irone"].dilution == pytest.approx(0.10)
    assert (available["Alpha Irone"].fraction_basis, available["Alpha Irone"].carrier) == (
        "mass_fraction",
        "dep",
    )
    assert available["Opoponax Resinoid"].carrier == "dep"
    assert available["Myrrh EO"].carrier == "dep"
    assert available["Red Mandarin EO"].dilution == pytest.approx(1.0)
    # New, explicitly received tinctures do not revive the retired 20% stocks.
    assert "Turkish Storax Tincture" not in available
    assert "Vietnamese Benzoin Tincture" not in available


def test_v5_2_acetyl_pyrazine_scopes_carrier_hold_to_working_stock() -> None:
    stocks = [
        stock
        for stock in materialize_current_inventory(apply_user_overlay=False).stocks
        if stock.identity_name == "2-Acetyl Pyrazine"
    ]

    assert {stock.dilution for stock in stocks} == {1.0, 0.01}
    neat = next(stock for stock in stocks if stock.dilution == pytest.approx(1.0))
    working = next(stock for stock in stocks if stock.dilution == pytest.approx(0.01))
    assert (neat.fraction_basis, neat.carrier, neat.execution_ready) == (
        "neat",
        "",
        True,
    )
    assert (
        working.fraction_basis,
        working.carrier,
        working.execution_ready,
    ) == ("unspecified", "", False)
    assert neat.stock_id != working.stock_id
    assert neat.source_rows == working.source_rows == (6,)


def test_v5_neat_naturals_with_open_lot_details_remain_raw_volume_ready() -> None:
    expected = {
        "Blood Orange Oil Sicilian",
        "Blue Chamomile EO",
        "Elemi EO",
        "Lime Distilled EO",
        "Orange Peel EO",
        "Pine EO",
        "Helichrysum EO",
    }
    rows = [
        stock
        for stock in materialize_current_inventory(apply_user_overlay=False).stocks
        if stock.identity_name in expected
    ]

    assert {stock.identity_name for stock in rows} == expected
    assert all(stock.dilution == pytest.approx(1.0) for stock in rows)
    assert all(stock.fraction_basis == "neat" for stock in rows)
    assert all(stock.carrier == "" for stock in rows)
    assert all(stock.execution_ready is True for stock in rows)
    requirements = {
        row.identity_name: row
        for row in materialize_current_inventory(apply_user_overlay=False).requirements
        if row.identity_name in expected
    }
    assert all("LOT DETAIL OPEN" in row.status for row in requirements.values())


def test_v5_preserves_beta_ionone_multiple_stocks_and_preparation_state() -> None:
    beta = _stocks_for("Beta Ionone")

    assert {row.dilution for row in beta} == {1.0, 0.001}
    assert len({row.stock_id for row in beta}) == 2
    # 2026-10-15: the 0.1% in TEC has a basis (Kenny's w/w rule), so it is ready.
    assert next(row for row in beta if row.dilution == pytest.approx(0.001)).execution_ready is True
    assert any(
        row.requested_fraction == pytest.approx(0.01)
        and row.disposition == "PREPARATION_REQUIRED"
        for row in _requirements_for("Beta Ionone")
    )


@pytest.mark.parametrize(
    ("identity", "owned_fractions", "prepared_fractions"),
    [
        ("Carrot Seed EO", {1.0}, {0.01, 0.10}),
        ("Heliotropal", {1.0}, {0.10}),
        ("Citronellol", {1.0}, {0.10}),
        ("Dihydro Beta Ionone", {1.0}, {0.10}),
    ],
)
def test_v5_neat_only_materials_require_preparation_receipts(
    identity: str,
    owned_fractions: set[float],
    prepared_fractions: set[float],
) -> None:
    stocks = _stocks_for(identity)
    requirements = _requirements_for(identity)

    assert {row.dilution for row in stocks} == owned_fractions
    assert len({row.stock_id for row in stocks}) == len(stocks)
    assert {
        row.requested_fraction
        for row in requirements
        if row.disposition == "PREPARATION_REQUIRED"
    } == prepared_fractions


def test_v5_neroli_is_owned_only_as_ten_percent_dpg() -> None:
    # This immutable parent was correct for V5, not the current user successor.
    neroli = [
        stock for stock in materialize_current_inventory(apply_user_overlay=False).stocks
        if stock.identity_name == "Neroli EO"
    ]

    assert len(neroli) == 1
    assert neroli[0].dilution == pytest.approx(0.10)
    assert (neroli[0].carrier, neroli[0].execution_ready) == ("dpg", True)
    assert not any(row.dilution == pytest.approx(1.0) for row in neroli)


def test_current_inventory_parser_deduplicates_ids_not_highest_concentration() -> None:
    beta = [
        record
        for record in parse_current_inventory(unique=True, include_unavailable=False)
        if record.identity_name == "Beta Ionone"
    ]

    assert {record.dilution for record in beta} == {0.001, 1.0}
    assert len({record.stock_id for record in beta}) == 2


def test_direct_user_galbanum_correction_removes_v5_owned_stock() -> None:
    assert _stocks_for("Galbanum EO") == []

    galbanum = [
        record
        for record in parse_current_inventory(unique=False, include_unavailable=True)
        if record.identity_name == "Galbanum EO"
    ]
    assert len(galbanum) == 1
    assert galbanum[0].status == "gap"
    assert galbanum[0].execution_ready is False
    assert galbanum[0].source_rows == (114,)
    assert "USER CONFIRMED NO GALBANUM 2026-09-02" in galbanum[0].raw_name


@pytest.mark.parametrize(
    ("material", "fraction", "reason"),
    [
        ("Cedarwood Atlas", 1.0, "inventory_gap"),
        ("Carrot Seed EO", 0.10, "preparation_required"),
        ("Citronellol", 0.10, "preparation_required"),
        ("Dihydro Beta Ionone", 0.10, "preparation_required"),
    ],
)
def test_preflight_reports_v5_gap_or_preparation_instead_of_assuming_neat(
    material: str,
    fraction: float,
    reason: str,
) -> None:
    formula = {
        "ingredients_ul": {material: 10.0},
        "dilutions": {material: fraction},
        "stock_specs": {
            material: {
                "fraction": fraction,
                "fraction_basis": "unspecified",
                "carrier": "",
                "declared": True,
            }
        },
    }

    check = _dilution_consistency_check(formula)

    assert check.status == "FAIL"
    assert check.data["issues"][0]["reason"] == reason


def test_preflight_accepts_exact_user_overlay_alpha_irone_stock() -> None:
    formula = {
        "ingredients_ul": {"Alpha Irone": 10.0},
        "dilutions": {"Alpha Irone": 0.10},
        "stock_specs": {
            "Alpha Irone": {
                "fraction": 0.10,
                "fraction_basis": "mass_fraction",
                "carrier": "dep",
                "declared": True,
            }
        },
    }

    check = _dilution_consistency_check(formula)

    assert check.status == "PASS"
    spec = check.data["resolved_stock_specs"]["Alpha Irone"]
    # 2026-10-20: the 10% DEP stock was re-issued in the v26 overlay with its
    # PerfumersWorld documents, so it now carries that overlay's authority.
    assert spec["inventory_authority"] == "USER_CURRENT_PHYSICAL_INVENTORY_AUTHORITY_20261014"
    assert spec["stock_id"].startswith("inventory:user-20261014:")


def test_preflight_accepts_current_jojoba_neroli_and_v5_javanol_stocks() -> None:
    # Kenny confirmed 2026-10-15 that he has no neat Neroli; his only Neroli
    # is the 10% in jojoba recorded in the 2026-10-14 overlay.
    formula = {
        "ingredients_ul": {"Neroli EO": 10.0, "Javanol": 5.0},
        "dilutions": {"Neroli EO": 0.10, "Javanol": 0.20},
        "stock_specs": {
            "Neroli EO": {
                "fraction": 0.10,
                "fraction_basis": "mass_fraction",
                "carrier": "jojoba",
                "declared": True,
            },
            "Javanol": {
                "fraction": 0.20,
                "fraction_basis": "unspecified",
                "carrier": "dpg",
                "declared": True,
            },
        },
    }

    check = _dilution_consistency_check(formula)

    assert check.status == "PASS"
    assert check.data["inventory_source_workbook_sha256"] == (
        CURRENT_INVENTORY_WORKBOOK_SHA256
    )
    assert {row["material"] for row in check.data["matched_stocks"]} == {
        "Neroli EO",
        "Javanol",
    }
    for material, spec in check.data["resolved_stock_specs"].items():
        assert spec["authority"] == "formula_row+inventory_snapshot"
        assert spec["inventory_authority"] == (
            "USER_CURRENT_PHYSICAL_INVENTORY_AUTHORITY_20261014"
            if material == "Neroli EO"
            else CURRENT_INVENTORY_AUTHORITY
        )
        assert spec["stock_id"].startswith(
            "inventory:user-20261014:" if material == "Neroli EO" else "inventory:v5:"
        )


def test_preflight_rejects_neat_neroli_no_longer_owned() -> None:
    formula = {
        "ingredients_ul": {"Neroli EO": 10.0},
        "dilutions": {"Neroli EO": 1.0},
        "stock_specs": {
            "Neroli EO": {
                "fraction": 1.0,
                "fraction_basis": "neat",
                "carrier": "",
                "declared": True,
            },
        },
    }

    check = _dilution_consistency_check(formula)

    assert check.status == "FAIL"
    assert [
        (issue["material"], issue["reason"], issue["inventory_dilutions"])
        for issue in check.data["issues"]
    ] == [("Neroli EO", "stock_fraction_mismatch", [0.1])]
