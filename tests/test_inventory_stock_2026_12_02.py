"""Kenny's stock news of 2 Dec 2026 (overlay STK-250).

His words in another thread of the project, relayed to the Stock data thread (15:01:52 UTC):
"Hexyl salicylate is back in stock with iso e super and blackcurrant absolute 10%". His
PerfumersWorld mails show order 261127-01522986a (Blackcurrant Absolute 10% in DPG 5FB20096, 2 g;
Hexyl Salicylate 3OG00230, 10 g) and order 261127-035259ba2 (Iso E Super 3WY00244, 10 g) shipped
together by Thai EMS EQ291308050TH on 30 Nov 2026."""

from __future__ import annotations

from engine import inventory_parser as inventory
from engine.inventory_parser import parse_current_inventory

QUOTE = "Hexyl salicylate is back in stock with iso e super and blackcurrant absolute 10%"


def _records() -> dict:
    overlay = inventory.load_current_user_inventory_overlay(require_live_inventory_binding=True)
    return {r["record_id"]: r for r in overlay["delta_records"]}


def _owned(name: str) -> list:
    return [s for s in parse_current_inventory(unique=False) if s.name == name and s.status == "owned"]


def test_new_blackcurrant_10pct_bottle_is_owned_and_replaces_v5_row_49():
    record = _records()["INV-USER-20261014-STK-250"]
    assert record["state"] == "OWNED"
    assert record["source_quote"] == QUOTE
    assert record["supplier_product"]["sku"] == "5FB20096"
    assert record["supplier_product"]["order"] == "261127-01522986a"
    assert record["supersedes_parent_stocks"] == [{"source_row": 49, "fraction": 0.1}]
    (override,) = record["requirement_overrides"]
    assert override["source_row"] == 49 and override["disposition"] == "OWNED"
    (stock,) = _owned("Blackcurrant Absolute 10%")
    assert stock.stock_id.startswith("inventory:user-20261014:")
    assert (stock.dilution, stock.fraction_basis, stock.carrier) == (0.1, "mass_fraction", "dpg")
    assert stock.execution_ready is True


def test_used_up_record_keeps_its_history():
    record = _records()["INV-USER-20261014-STK-040"]
    assert record["state"] == "NOT_OWNED" and record["stock"] is None
    assert record["used_up_stock"]["fraction"] == 0.1


def test_hexyl_salicylate_and_iso_e_super_stay_owned_neat():
    for name in ("Hexyl Salicylate", "Iso E Super"):
        stocks = _owned(name)
        assert stocks, name
        assert all(s.dilution == 1.0 for s in stocks), name
