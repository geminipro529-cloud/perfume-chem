import copy
import hashlib
import json

import pytest

from engine import inventory_parser as inventory


def _stocks(identity_name: str):
    return [
        stock
        for stock in inventory.materialize_current_inventory().stocks
        if stock.identity_name == identity_name
    ]


def test_v17_overlay_remains_pinned_to_its_historical_receipt_and_inventory() -> None:
    path = inventory.R5_REMAINING_STOCK_FORMS_V3_USER_INVENTORY_OVERLAY_PATH
    normalized = path.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(normalized).hexdigest() == (
        inventory.R5_REMAINING_STOCK_FORMS_V3_USER_INVENTORY_OVERLAY_SHA256
    )
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["schema_version"].endswith("_v17")
    assert payload["source"]["inventory_text_size_bytes"] == 28251
    assert payload["source"]["inventory_text_sha256"] == (
        "1b4324da5a35cebe8c59959e58276d84ac8f2f0e0e6f3239fdef0a4250d8df71"
    )
    loaded = inventory.load_current_user_inventory_overlay(path)
    assert loaded["schema_version"].endswith("_v17")
    assert len(loaded["delta_records"]) == 12

    receipt = (
        inventory.PROJECT_ROOT
        / "data/governance/"
        "inventory_user_confirmation_20260924_r5_remaining_stock_forms_v3.json"
    )
    assert hashlib.sha256(receipt.read_bytes()).hexdigest() == (
        inventory.R5_REMAINING_STOCK_FORMS_V3_CONFIRMATION_SHA256
    )


# Until 2026-10-28 these were held for BOTTLE_LOT_AND_PREPARATION_RECEIPTS_MISSING. Kenny's "Clear on
# order evidence" card cleared them with the PerfumersWorld order recorded and the lot "not recorded"
# (v26 STK-209, STK-211). His "Labdanum Resinoid" is PW's Labdanum Absolute 10% in DPG ("I have two
# right now, one is that one from PW another is from MSR"). Tonka Bean Absolute left on 2026-10-15
# and Opoponax Resinoid on 2026-10-28 (v26 STK-207). The Labdanum 10% left on 2026-12-13 ("I only
# have Labdanum 50% in Ethanol", STK-209 not owned, STK-264).
@pytest.mark.parametrize(
    ("identity_name", "fraction", "carrier"),
    [("Olibanum Resinoid", 0.5, "dpg")],
)
def test_percentage_stocks_are_mass_fraction_and_cleared_on_order_evidence(
    identity_name: str,
    fraction: float,
    carrier: str,
) -> None:
    (stock,) = [s for s in _stocks(identity_name) if s.dilution == pytest.approx(fraction)]
    assert stock.fraction_basis == "mass_fraction"
    assert stock.carrier == carrier
    assert stock.execution_ready is True
    assert stock.execution_hold_reason == ""


def test_mimosa_is_released_by_the_owner_use_as_is_decision() -> None:
    # 2026-10-08: Kenny kept the Mimosa 10% w/w in DPG as it is (v22 overlay); the
    # bottle-lot and preparation receipts are still missing and stay recorded as such.
    stocks = _stocks("Mimosa Absolute")
    assert len(stocks) == 1
    stock = stocks[0]
    assert stock.dilution == pytest.approx(0.1)
    assert (stock.fraction_basis, stock.carrier) == ("mass_fraction", "dpg")
    assert stock.execution_ready is True
    assert stock.stock_id.startswith("inventory:user-20261008:")


# Cedrat FCF Sicilian and Geranyl Acetate were cleared on 2026-10-15 and Hedione HC on 2026-10-27
# (MySkinRecipes lot X6K6NQ, STK-178). The last three were cleared on the 2026-10-28 "Clear on order
# evidence" card (v26 STK-210, STK-214, STK-216; Spike Lavender is from Chemipan). Ethyl Linalool
# (STK-210) was used up on 2026-12-11.
@pytest.mark.parametrize("identity_name", ["Spike Lavender EO", "Linalool Oxide"])
def test_exact_neat_products_are_materialized_and_cleared_on_order_evidence(
    identity_name: str,
) -> None:
    stocks = _stocks(identity_name)
    assert len(stocks) == 1
    stock = stocks[0]
    assert stock.dilution == pytest.approx(1.0)
    assert stock.fraction_basis == "neat"
    assert stock.carrier == ""
    assert stock.execution_ready is True


def test_gamma_coeur_is_depleted_without_family_substitution() -> None:
    assert _stocks("Methyl Ionone Gamma Coeur") == []
    payload = inventory.load_current_user_inventory_overlay()
    record = next(
        record
        for record in payload["records"]
        if record["canonical_name"] == "Methyl Ionone Gamma Coeur"
    )
    assert record["state"] == "NOT_OWNED"
    assert record["stock"] is None
    assert all(
        stock.identity_name != "Alpha Isomethyl Ionone"
        for stock in inventory.materialize_current_inventory().stocks
        if stock.identity_name == "Methyl Ionone Gamma Coeur"
    )
    assert len(_stocks("Alpha Isomethyl Ionone")) == 1


@pytest.mark.parametrize(
    ("identity_name", "stock_id"),
    [
        ("Black Pepper EO", "inventory:v5:4bb69da9b62fe8fbd8bb"),
        ("Nutmeg EO", "inventory:user-20260830:caa7c7f7418d43c86660"),
    ],
)
def test_neat_parent_does_not_create_required_r5_working_stock(
    identity_name: str,
    stock_id: str,
) -> None:
    stock = next(
        stock
        for stock in inventory.materialize_current_inventory().stocks
        if stock.stock_id == stock_id
    )
    assert stock.identity_name == identity_name
    assert stock.dilution == pytest.approx(1.0)
    assert stock.fraction_basis == "neat"


def test_neat_heliotropal_parent_is_his_liquid_bottle() -> None:
    # The R5 parent was V5 row 131 (inventory:v5:593f575b080f30401f9b). Kenny, 2 Nov 2026:
    # "Heliotropal is liquid and neat"; STK-247 replaces that row with the same neat stock.
    stocks = [
        stock
        for stock in inventory.materialize_current_inventory().stocks
        if stock.identity_name == "Heliotropal"
    ]
    assert len(stocks) == 1
    stock = stocks[0]
    assert stock.dilution == pytest.approx(1.0)
    assert stock.fraction_basis == "neat"
    assert stock.physical_form == "liquid"
    assert stock.execution_ready
    assert stock.stock_id.startswith("inventory:user-20261014:")


def test_v17_loader_rejects_record_mutation() -> None:
    payload = json.loads(
        inventory.R5_REMAINING_STOCK_FORMS_V3_USER_INVENTORY_OVERLAY_PATH.read_text(
            encoding="utf-8"
        )
    )
    candidate = copy.deepcopy(payload)
    candidate["records"][0]["stock"]["fraction_basis"] = "volume_fraction"
    with pytest.raises(inventory.InventoryAuthorityError, match="exact records drift"):
        inventory._load_20260924_r5_remaining_stock_forms_v3_successor(
            candidate,
            require_live_inventory_binding=False,
        )


def test_v16_predecessor_remains_loadable_and_pinned() -> None:
    predecessor = inventory.load_current_user_inventory_overlay(
        inventory.R5_STOCK_CLARIFICATIONS_V2_USER_INVENTORY_OVERLAY_PATH
    )
    assert predecessor["schema_version"].endswith("_v16")
    assert len(predecessor["delta_records"]) == 3
