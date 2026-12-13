"""Kenny's stock news of 11 Dec 2026 (overlay STK-254..261).

His words in the project chat, relayed to the Stock data thread (18:36:15 UTC): "Add globanone 50% in
DPG, ambrettolide, helvetolide, clearwood, vanillin powder, ambrofix powder, allyl amyl glycolate neat,
allyl caproate, orange flower absolute 10% in DPG, caramel furanone 0.03%, and ethyl maltol powder to
the inventory". Seven came in PerfumersWorld orders 261208-084648d97 and 261208-0851172df (one Thai
EMS parcel, EQ291310844TH); Helvetolide, Clearwood and Orange Flower Absolute 10% in DPG were already
owned in those forms."""

from __future__ import annotations

import pytest

from engine import inventory_parser as inventory
from engine.inventory_parser import parse_current_inventory

QUOTE = (
    "Add globanone 50% in DPG, ambrettolide, helvetolide, clearwood, vanillin powder, ambrofix powder, "
    "allyl amyl glycolate neat, allyl caproate, orange flower absolute 10% in DPG, caramel furanone 0.03%, "
    "and ethyl maltol powder to the inventory"
)

NEW = {
    # record: (identity, dilution, carrier, physical form, PerfumersWorld SKU or None)
    "STK-254": ("Ambrettolide", 1.0, "", "liquid", None),
    "STK-255": ("Globanone", 0.5, "dpg", "solution", None),
    "STK-256": ("Ambrofix Crystals", 1.0, "", "crystals", "1UW16861"),
    "STK-257": ("Vanillin", 1.0, "", "crystals", "1VW00456"),
    "STK-258": ("Ethyl Maltol", 1.0, "", "crystals", "1VF00175"),
    "STK-259": ("Allyl Amyl Glycolate", 1.0, "", "liquid", "4FG00029"),
    "STK-260": ("Allyl Caproate", 1.0, "", "liquid", "4FC02995"),
    "STK-261": ("Caramel Furanone", 0.0003, "dpg", "solution", "5VE14324"),
}


def _records() -> dict:
    overlay = inventory.load_current_user_inventory_overlay(require_live_inventory_binding=True)
    return {r["record_id"]: r for r in overlay["delta_records"]}


def _owned_by_record() -> dict:
    return {
        s.source_ref.rsplit("#", 1)[-1]: s
        for s in parse_current_inventory(unique=False)
        if s.status == "owned" and s.source_ref and "#INV-USER-20261014-STK-" in s.source_ref
    }


@pytest.mark.parametrize("short_id", sorted(NEW))
def test_each_new_bottle_is_one_owned_stock(short_id: str) -> None:
    identity, dilution, carrier, form, sku = NEW[short_id]
    record_id = f"INV-USER-20261014-{short_id}"
    record = _records()[record_id]
    assert record["state"] == "OWNED" and record["source_quote"] == QUOTE
    if sku:
        assert record["supplier_product"]["sku"] == sku
        assert record["supplier_product"]["tracking"] == "Thai EMS EQ291310844TH"
    else:
        assert "supplier_product" not in record  # no order mail found; supplier not asserted
    stock = _owned_by_record()[record_id]
    assert stock.identity_name == identity
    assert (stock.dilution, stock.carrier, stock.physical_form) == (pytest.approx(dilution), carrier, form)
    assert stock.execution_ready is True


def test_globanone_fills_v5_row_122():
    (override,) = _records()["INV-USER-20261014-STK-255"]["requirement_overrides"]
    assert override["source_row"] == 122 and override["disposition"] == "OWNED"
    rows = [s for s in parse_current_inventory(unique=False, include_unavailable=True) if 122 in s.source_rows]
    assert all(s.status != "gap" for s in rows)


def test_run_out_records_keep_their_history():
    records = _records()
    for old in ("STK-157", "STK-232", "STK-233"):
        assert records[f"INV-USER-20261014-{old}"]["state"] == "NOT_OWNED"


def test_restocked_bottles_need_no_new_record():
    owned = {s.identity_name or s.name for s in parse_current_inventory(unique=False) if s.status == "owned"}
    assert {"Helvetolide", "Clearwood", "Orange Flower Absolute"} <= owned
    names = [r["canonical_name"] for r in _records().values() if r["record_id"] >= "INV-USER-20261014-STK-254"]
    assert not {"Helvetolide", "Clearwood", "Orange Flower Absolute"} & set(names)


AMBER_XTREME_QUOTE = "There is no more Amber Xtreme"


def test_amber_xtreme_is_used_up() -> None:
    # Kenny, 11 Dec 2026 20:19:46 UTC (relayed to the Stock data thread). His only bottle was
    # the 10% w/w in DEP recorded on 28 Aug (INV-USER-20260828-002).
    record = _records()["INV-USER-20261014-STK-262"]
    assert (record["canonical_name"], record["state"], record["stock"]) == ("Amber Xtreme", "NOT_OWNED", None)
    assert record["source_quote"] == AMBER_XTREME_QUOTE
    overlay = inventory.load_current_user_inventory_overlay(require_live_inventory_binding=True)
    assert "INV-USER-20260828-002" in {r["record_id"] for r in overlay["retired_records"]}
    amber = [m for m in parse_current_inventory() if m.identity_name == "Amber Xtreme"]
    assert [(m.status, m.stock_id) for m in amber] == [("gap", "requirement:v5:r23")]


def test_ethyl_linalool_is_used_up() -> None:
    # Kenny, 11 Dec 2026 22:17:10 UTC (relayed to the Stock data thread): "There is no more ethyl
    # linalool". His only bottle (neat PerfumersWorld 4LL11499) is edited in place, the STK-040 way.
    record = _records()["INV-USER-20261014-STK-210"]
    assert (record["canonical_name"], record["state"], record["stock"]) == ("Ethyl Linalool", "NOT_OWNED", None)
    assert record["source_quote"] == "There is no more ethyl linalool"
    assert record["used_up_stock"]["fraction_basis"] == "neat"
    assert not [m for m in parse_current_inventory() if m.identity_name == "Ethyl Linalool"]


def test_jasmine_sambac_is_used_up() -> None:
    # Kenny, 11 Dec 2026 22:21:13 UTC (relayed to the Stock data thread): "There is no more jasmine
    # sambac". His only sambac stock was the Absolute 10% in DPG (V5 rows 146-147).
    record = _records()["INV-USER-20261014-STK-062"]
    assert (record["state"], record["stock"]) == ("NOT_OWNED", None)
    assert record["source_quote"] == "There is no more jasmine sambac"
    assert record["used_up_stock"]["fraction"] == 0.1
    assert not [m for m in parse_current_inventory() if "sambac" in m.identity_name.lower() and m.status == "owned"]


def test_habanolide_is_used_up() -> None:
    # Kenny, 12 Dec 2026 23:10:36 UTC (relayed to the Stock data thread): "There is no more
    # Habanolide". His only bottle was the neat PerfumersWorld 3XA09821 on V5 row 126.
    record = _records()["INV-USER-20261014-STK-263"]
    assert (record["canonical_name"], record["state"], record["stock"]) == ("Habanolide", "NOT_OWNED", None)
    assert record["source_quote"] == "There is no more Habanolide"
    habanolide = [m for m in parse_current_inventory() if m.identity_name == "Habanolide"]
    assert [(m.status, m.stock_id) for m in habanolide] == [("gap", "requirement:v5:r126")]


def test_only_labdanum_is_50_percent_in_ethanol() -> None:
    # Kenny, 13 Dec 2026 19:06:55 UTC (relayed to the Stock data thread): "I only have Labdanum
    # 50% in Ethanol". The neat MySkinRecipes absolute and PW's 10% in DPG are no longer owned.
    records = _records()
    new = records["INV-USER-20261014-STK-264"]
    assert new["source_quote"] == "I only have Labdanum 50% in Ethanol"
    assert (new["stock"]["fraction"], new["stock"]["fraction_basis"], new["stock"]["carrier"]) == (
        0.5, "mass_fraction", "ethanol")
    for old in ("INV-USER-20261014-STK-171", "INV-USER-20261014-STK-209"):
        assert (records[old]["state"], records[old]["stock"]) == ("NOT_OWNED", None)
    labdanum = [m for m in parse_current_inventory() if "labdanum" in m.identity_name.lower()]
    assert [(m.dilution, m.carrier, m.status) for m in labdanum] == [(0.5, "ethanol", "owned")]


def test_alpha_terpineol_is_owned_neat_from_the_pw_order() -> None:
    # Kenny, 13 Dec 2026 20:36:50 UTC (relayed to the Stock data thread): "I have alpha terpineol".
    # No strength given; his only purchase is PerfumersWorld 3KL00430, 2 g, recorded neat as supplied.
    record = _records()["INV-USER-20261014-STK-265"]
    assert record["source_quote"] == "I have alpha terpineol"
    assert record["supplier_product"]["sku"] == "3KL00430"
    assert record["authority_limits"]["user_strength_asserted"] is False
    terpineol = [m for m in parse_current_inventory() if m.identity_name == "Alpha Terpineol"]
    assert [(m.dilution, m.fraction_basis, m.status) for m in terpineol] == [(1.0, "neat", "owned")]


def test_adoxal_10_percent_is_used_up() -> None:
    # Kenny, 13 Dec 2026: "Is there a replacement for Adoxal 10% in DPG" (19:49 UTC), then "So I need to
    # rebuy adoxal, ..." (20:38 UTC). His only Adoxal, STK-035, is edited in place to not owned.
    record = _records()["INV-USER-20261014-STK-035"]
    assert (record["state"], record["stock"]) == ("NOT_OWNED", None)
    assert record["used_up_stock"]["fraction"] == 0.1
    assert not [m for m in parse_current_inventory() if "adoxal" in m.identity_name.lower()]


def test_nympheal_and_methyl_pamplemousse_are_used_up() -> None:
    # Kenny, 13 Dec 2026 20:43:09 UTC (Iris Suede thread, relayed): "Replace nympheal and methyl
    # pamplemousse, I don't have those in my inventory anymore. ..."
    records = _records()
    for record_id, row in (("INV-USER-20261014-STK-266", 185), ("INV-USER-20261014-STK-267", 259)):
        record = records[record_id]
        assert (record["state"], record["stock"]) == ("NOT_OWNED", None)
        assert record["requirement_overrides"][0]["source_row"] == row
    left = [m for m in parse_current_inventory(unique=False)
            if m.identity_name.lower().startswith(("nympheal", "methyl pamplemousse"))]
    assert {m.status for m in left} <= {"gap"}


def test_cis_3_hexenol_10_percent_in_dpg_is_owned_beside_the_1_percent() -> None:
    # Kenny, 13 Dec 2026 20:53:30 UTC (relayed): "Tobacco abs, cis 3 hexenol is in 10% DPG, calone is
    # in 1% DPG". Tobacco Absolute 10% in DPG and Calone 1% in DPG were already owned.
    record = _records()["INV-USER-20261014-STK-268"]
    assert record["source_quote"] == "Tobacco abs, cis 3 hexenol is in 10% DPG, calone is in 1% DPG"
    hexenol = sorted(
        (m.dilution, m.carrier) for m in parse_current_inventory(unique=False)
        if m.identity_name == "cis-3-Hexenol" and m.status == "owned"
    )
    assert hexenol == [(0.01, "ethanol"), (0.1, "dpg")]
