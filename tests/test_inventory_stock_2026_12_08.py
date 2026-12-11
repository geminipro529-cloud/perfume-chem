"""Kenny's stock news of 8 Dec 2026 (overlay STK-251).

His words in another thread of the project, relayed to the Stock data thread (17:10:54 UTC):
"Exaltolide is currently out of stock, but exaltolide and ambrettolide will be in stock in 2 days."
The neat bottle (13 Oct, INV-USER-20261013-NEW-003) is retired. The incoming bottles are not
owned until he confirms they arrived."""

from __future__ import annotations

from engine import inventory_parser as inventory
from engine.inventory_parser import parse_current_inventory

QUOTE = "Exaltolide is currently out of stock, but exaltolide and ambrettolide will be in stock in 2 days."


def _overlay() -> dict:
    return inventory.load_current_user_inventory_overlay(require_live_inventory_binding=True)


def _owned(name: str) -> list:
    return [s for s in parse_current_inventory(unique=False) if s.name == name and s.status == "owned"]


def test_neat_exaltolide_is_used_up():
    overlay = _overlay()
    record = {r["record_id"]: r for r in overlay["delta_records"]}["INV-USER-20261014-STK-251"]
    assert record["state"] == "NOT_OWNED" and record["stock"] is None
    assert record["source_quote"] == QUOTE
    assert "INV-USER-20261013-NEW-003" in overlay["superseded_record_ids"]
    assert all(r["record_id"] != "INV-USER-20261013-NEW-003" for r in overlay["records"])
    # The new bottle of 10 Dec (STK-252) is the only neat Exaltolide stock now.
    assert [s.source_ref.rsplit("#", 1)[-1] for s in _owned("Exaltolide")] == ["INV-USER-20261014-STK-252"]


def test_exaltolide_10pct_dpg_stays_owned():
    (stock,) = _owned("Exaltolide 10% in DPG")
    assert (stock.dilution, stock.carrier) == (0.1, "dpg")


def test_ambrettolide_is_owned_only_once_it_arrived():
    # It arrived on 11 Dec 2026 (STK-254); before that no Ambrettolide was owned.
    owned = [s for s in parse_current_inventory(unique=False) if "ambrettolide" in s.name.lower() and s.status == "owned"]
    assert [s.source_ref.rsplit("#", 1)[-1] for s in owned] == ["INV-USER-20261014-STK-254"]
