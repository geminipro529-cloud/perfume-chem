"""Received purchase facts, stock separation, and immutable predecessor contracts."""

from __future__ import annotations

import copy
import hashlib
import json
from decimal import Decimal
from pathlib import Path

import pytest

import engine.inventory_parser as inventory
from engine.name_utils import normalize_name
from engine.personal_inventory import materialize_personal_inventory


def _receipt() -> dict:
    return json.loads(inventory.PW_RECEIVED_INVENTORY_RECEIPT_PATH.read_text(encoding="utf-8"))


def _head() -> dict:
    return json.loads(inventory.PW_RECEIVED_USER_INVENTORY_OVERLAY_PATH.read_text(encoding="utf-8"))


def test_received_order_totals_and_all_stock_forms_are_visible() -> None:
    receipt = _receipt()
    assert len(receipt["records"]) == 53
    assert sum(Decimal(row["received_quantity_g"]) for row in receipt["records"]) == 133
    stocks = materialize_personal_inventory().stocks
    # Received bottles Kenny has since used up: Ambrofix Crystals on 2026-10-29 (STK-232)
    # and Orris Butter 10% in DPG on 2026-11-02 (STK-077).
    # The neat Allyl Amyl Glycolate is not owned since 2026-11-27 (STK-157): his only AAG is 10% in DPG.
    # Ambrofix Crystals and neat Allyl Amyl Glycolate ran out (STK-232, STK-157) and came back as new
    # PerfumersWorld bottles on 11 Dec 2026 (STK-256, STK-259), so their identities are visible again.
    # Habanolide was used up on 2026-12-12 (STK-263) and restocked on 2026-12-15 (STK-269), so it is
    # visible again.
    used_up = {
        normalize_name("Orris Concrete Orris Butter"),
    }
    for row in receipt["records"]:
        visible = any(
            normalize_name(stock.identity_name or stock.name) == normalize_name(row["inventory_identity"])
            and stock.dilution == float(row["stock_fraction_decimal"])
            and stock.carrier.casefold() == row["carrier"].casefold()
            for stock in stocks
        )
        assert visible is (normalize_name(row["inventory_identity"]) not in used_up), row["supplier_product_name"]


def test_v19_binds_live_inventory_and_preserves_v18_stock_identity() -> None:
    head = _head()
    raw = inventory.INVENTORY_PATH.read_bytes().replace(b"\r\n", b"\n")
    assert head["source"]["inventory_text_sha256"] == hashlib.sha256(raw).hexdigest()
    assert head["source"]["inventory_text_size_bytes"] == len(raw)
    assert head["predecessor"]["normalized_text_sha256"] == inventory.AIMI_IDENTITY_USER_INVENTORY_OVERLAY_SHA256
    stocks = inventory.materialize_current_inventory().stocks
    aimi = [stock for stock in stocks if stock.identity_name == "Alpha Isomethyl Ionone"]
    assert len(aimi) == 1
    assert aimi[0].stock_id == "inventory:user-20260930:0f2e7662198d3a10bd1a"
    assert aimi[0].execution_ready is True


def test_new_dilutions_and_iris_products_are_not_collapsed() -> None:
    stocks = materialize_personal_inventory().stocks
    buccoxime = [stock for stock in stocks if stock.identity_name == "Buccoxime"]
    assert {(stock.dilution, stock.carrier) for stock in buccoxime} == {(1.0, ""), (0.1, "dpg")}
    ambrocenide = next(stock for stock in stocks if stock.identity_name == "Ambrocenide")
    # 2026-10-15: Kenny's w/w rule gives PerfumersWorld's 10% in TEC its basis.
    assert (ambrocenide.dilution, ambrocenide.fraction_basis, ambrocenide.carrier) == (0.1, "mass_fraction", "tec")
    assert ambrocenide.execution_ready is True
    # Kenny, 2 Nov 2026: "Orris butter 10% is out, there is only orris butter 50%".
    assert not [stock for stock in stocks if stock.identity_name == "Orris Concrete Orris Butter"]
    butter = next(stock for stock in stocks if stock.name == "Orris Butter 50% in EtOH")
    assert butter.dilution == 0.5 and butter.carrier == "ethanol"
    liquid = [stock for stock in stocks if stock.identity_name == "Orris Liquid"]
    # The user lifted the Orris Liquid compounding hold on 2026-10-08.
    assert liquid and not any(inventory.is_user_compounding_held(stock) for stock in liquid)
    assert not inventory.is_user_compounding_held(butter)


def test_received_kephalis_supersedes_absence_without_rewriting_history() -> None:
    previous = inventory.load_current_user_inventory_overlay(inventory.AIMI_IDENTITY_USER_INVENTORY_OVERLAY_PATH)
    old = next(record for record in previous["records"] if record["record_id"] == "INV-USER-20260907-007")
    assert old["state"] == "NOT_OWNED"
    current = inventory.load_current_user_inventory_overlay()
    assert old in current["retired_records"]
    assert any(record["canonical_name"] == "Kephalis" and record["state"] == "OWNED" for record in current["records"])
    admitted = [stock for stock in inventory.materialize_current_inventory().stocks if "user-20261007:" in stock.stock_id]
    # 2026-10-14: Kephalis (receipt line 23) left its intake hold in the v26 record.
    # 2026-10-15: eleven PerfumersWorld dilutions were re-recorded w/w in the v26 record.
    # 2026-10-25: fifteen fruit bottles left their intake hold ("All neat", v26 STK-149 to STK-163).
    # 2026-10-28: Cedryl Acetate (receipt line 34) left its intake hold ("Liquid", v26 STK-190).
    # 2026-10-28: C-12 Lauric (receipt line 15) left its intake hold ("1 g", v26 STK-195).
    # 2026-10-28: Acetoin (line 18), Ethyl Linalyl Acetate (line 38) and C-9 (line 17) left
    # their intake holds ("liquid", "ye", "ye"; v26 STK-198 to STK-200).
    # 2026-10-28: Maltol (line 47) left its intake hold ("Yes", v26 STK-205, weighed solid).
    # 2026-10-28: Methyl Diantilis (line 33) left its intake hold ("Neat liquid", v26 STK-206).
    # 2026-10-28: the last nine left their holds: Helvetolide, Coumarin, Magnolan, Lavandin and Lemon
    # Terpeneless on the "Clear on order evidence" card (v26 STK-208, 217-219), Octanal, Glycolierral,
    # Black Tea Base and Buccoxime on his bottle answers (v26 STK-220 to STK-223).
    assert admitted == []


def test_successor_rejects_changed_dose_or_authority() -> None:
    for field, value in (("fraction", 1.0), ("execution_ready", True)):
        candidate = copy.deepcopy(_head())
        candidate["records"][0]["stock"][field] = value
        with pytest.raises(inventory.InventoryAuthorityError, match="exact metadata drift"):
            inventory._load_20261007_pw_received_successor(candidate, require_live_inventory_binding=False)


def test_changed_receipt_or_live_text_is_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    receipt_path = tmp_path / "receipt.json"
    receipt_path.write_text("{}", encoding="utf-8")
    with monkeypatch.context() as patch:
        patch.setattr(inventory, "PW_RECEIVED_INVENTORY_RECEIPT_PATH", receipt_path)
        with pytest.raises(inventory.InventoryAuthorityError, match="receipt drift"):
            inventory._load_20261007_pw_received_successor(_head())
    text_path = tmp_path / "inventory.txt"
    text_path.write_text("changed", encoding="utf-8")
    with monkeypatch.context() as patch:
        patch.setattr(inventory, "INVENTORY_PATH", text_path)
        with pytest.raises(inventory.InventoryAuthorityError, match="live inventory text"):
            inventory._load_20261007_pw_received_successor(_head())


def test_receipt_and_predecessor_participate_in_materialization_fingerprint() -> None:
    fingerprint = inventory._inventory_materialization_fingerprint(
        inventory.CURRENT_INVENTORY_SNAPSHOT_PATH,
        apply_user_overlay=True,
        apply_user_completions=True,
    )
    paths = {record[0] for record in fingerprint}
    assert str(inventory.PW_RECEIVED_INVENTORY_RECEIPT_PATH.resolve()) in paths
    assert str(inventory.AIMI_IDENTITY_USER_INVENTORY_OVERLAY_PATH.resolve()) in paths
