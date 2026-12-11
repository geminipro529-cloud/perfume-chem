"""Kenny's stock news of 10 Dec 2026 (overlay STK-252, STK-253).

His words in another thread of the project, relayed to the Stock data thread:
12:57:02 UTC "Exaltolide, carbinol muguet, and majantol is in" and
12:57:54 UTC "There is no plan to buy l-carvone, Hedione HC is already in, there is only Calone 1%".
MySkinRecipes order #2206838 brought a new neat Exaltolide (lot XV24JW), Carbinol Muguet (the
same lot 70E1FQ as the owned STK-180 bottle) and Majantol (Lily Propanol, lot 81AYNQ)."""

from __future__ import annotations

import json
from pathlib import Path

import yaml

from engine import inventory_parser as inventory
from engine.inventory_parser import parse_current_inventory

ROOT = Path(__file__).resolve().parents[1]
QUOTE = "Exaltolide, carbinol muguet, and majantol is in"


def _records() -> dict:
    overlay = inventory.load_current_user_inventory_overlay(require_live_inventory_binding=True)
    return {r["record_id"]: r for r in overlay["delta_records"]}


def _owned(name: str) -> list:
    return [s for s in parse_current_inventory(unique=False) if s.name == name and s.status == "owned"]


def test_new_neat_exaltolide_bottle_is_owned():
    record = _records()["INV-USER-20261014-STK-252"]
    assert record["state"] == "OWNED" and record["source_quote"] == QUOTE
    assert record["supplier_product"]["order"] == "2206838"
    assert record["supplier_product"]["lot"] == "XV24JW"
    assert record["supplier_product"]["cas_on_coa"] == "106-02-5"
    (neat,) = [s for s in _owned("Exaltolide") if s.dilution == 1.0]
    assert neat.execution_ready is True
    assert neat.source_ref.endswith("#INV-USER-20261014-STK-252")
    # The 8 Dec run-out keeps its history.
    assert _records()["INV-USER-20261014-STK-251"]["state"] == "NOT_OWNED"


def test_majantol_is_owned_neat_with_its_ifra_limit():
    record = _records()["INV-USER-20261014-STK-253"]
    assert record["state"] == "OWNED" and record["source_quote"] == QUOTE
    assert record["supplier_product"]["cas_on_coa"] == "103694-68-4"
    (stock,) = _owned("Majantol")
    assert (stock.dilution, stock.physical_form) == (1.0, "liquid")
    ifra = json.loads((ROOT / "data/regulatory/ifra_cat4_51.json").read_text(encoding="utf-8"))
    row = ifra["materials"]["Majantol"]
    assert row["status"] == "restricted" and row["standard"] == "IFRA_STD_032"
    assert ifra["standards"]["IFRA_STD_032"]["cat4_limit_pct"] == 1.7


def test_majantol_material_data_is_cited():
    entries = yaml.safe_load((ROOT / "data/materials/M.yaml").read_text(encoding="utf-8"))
    (entry,) = [e for e in entries if e["canonical_name"] == "Majantol"]
    assert entry["cas"] == "103694-68-4" and entry["mw_g_mol"] == 178.28
    assert entry["logp"] == 3.4 and entry["vp_25c_pa"] == 4.1
    assert entry["odt_air_ppb"] is None  # no sourced air threshold yet (HOLD)
    for field in ("cas", "mw_g_mol", "density_25c_g_ml", "logp", "vp_25c_pa"):
        assert entry["provenance"][field]


def test_carbinol_muguet_needs_no_second_record():
    # Same MySkinRecipes product and lot as STK-180, so it stays one neat stock.
    assert len([s for s in _owned("Phenyl Ethyl Dimethyl Carbinol") if s.dilution == 1.0]) == 1


def test_second_message_changes_no_stock():
    assert not [s for s in parse_current_inventory(unique=False) if "carvone" in s.name.lower() and s.status == "owned"]
    assert [s.dilution for s in _owned("Hedione HC")] == [1.0]
    calone = [s for s in parse_current_inventory(unique=False) if "calone" in s.name.lower() and s.status == "owned"]
    assert calone and all(s.dilution == 0.01 for s in calone)
