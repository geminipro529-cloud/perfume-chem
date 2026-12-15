"""Kenny's stock corrections of 2026-10-14: Paradisamide 10%, Caryophyllene Acetate in DEP,
Sandalwood Base X3 and Kephalis neat, and Cedroxyde and Hindinol added neat."""

from __future__ import annotations

import copy
import hashlib
import json

import pytest

import engine.inventory_parser as inventory
from engine.pipeline.preflight import _dilution_consistency_check

OVERLAY_NAME = "inventory_user_authority_overlay_20261014_paradisamide_caryophyllene_acetate_woods.json"
# record id -> (identity name, fraction, fraction basis, carrier)
RECORDS = {
    "INV-USER-20261014-STK-001": ("Paradisamide", 0.1, "mass_fraction", "dpg"),
    "INV-USER-20261014-STK-002": ("Sandalwood Base X3", 1.0, "neat", ""),
    "INV-USER-20261014-STK-003": ("Caryophyllene Acetate", 0.2, "mass_fraction", "dep"),
    "INV-USER-20261014-STK-004": ("Kephalis", 1.0, "neat", ""),
    "INV-USER-20261014-STK-005": ("Cedroxyde", 1.0, "neat", ""),
    "INV-USER-20261014-STK-006": ("Hindinol", 1.0, "neat", ""),
    "INV-USER-20261014-STK-007": ("Beta Damascone", 0.1, "mass_fraction", "dpg"),
    "INV-USER-20261014-STK-008": ("Damascenone", 0.01, "mass_fraction", "dpg"),
    "INV-USER-20261014-STK-009": ("Anise EO", 0.01, "mass_fraction", "dpg"),
    "INV-USER-20261014-STK-010": ("Immortelle Absolute", 0.1, "mass_fraction", "dpg"),
    "INV-USER-20261014-STK-011": ("Oakmoss Absolute", 0.1, "mass_fraction", "dpg"),
    "INV-USER-20261014-STK-012": ("Violet Leaf Absolute", 0.1, "mass_fraction", "dpg"),
    "INV-USER-20261014-STK-013": ("Neroli EO", 0.1, "mass_fraction", "jojoba"),
    "INV-USER-20261014-STK-014": ("Myrrh EO", 0.5, "mass_fraction", "dpg"),
    "INV-USER-20261014-STK-015": ("Guaiacwood EO", 1 / 3, "mass_fraction", "dpg"),
    "INV-USER-20261014-STK-016": ("Suederal", 0.1, "mass_fraction", "dpg"),
}
# Kenny's 15 Oct answers, recorded after the neat-Neroli record.
ADDED_20261015 = {
    "INV-USER-20261014-STK-018": ("Aurantiol", 1.0, "neat", ""),
    "INV-USER-20261014-STK-019": ("Vietnamese Benzoin Tincture", 0.4, "mass_fraction", "ethanol"),
    "INV-USER-20261014-STK-020": ("Oman Frankincense Ethanol Tincture", 0.33, "mass_fraction", "ethanol"),
    "INV-USER-20261014-STK-021": ("Cedrat FCF Sicilian", 1.0, "neat", ""),
    "INV-USER-20261014-STK-022": ("Red Saffron Infusion", 1.0, "neat", ""),
    "INV-USER-20261014-STK-023": ("Alpha Damascone", 0.1, "mass_fraction", "dpg"),
    "INV-USER-20261014-STK-024": ("Aurantiol", 0.1, "mass_fraction", "dpg"),
}
# Kenny's answers to the small-jobs stock questions, 15 Oct 15:33 and 15:40 UTC.
ADDED_20261015_PM = {
    "INV-USER-20261014-STK-025": ("Damascol", 0.1, "mass_fraction", "dpg"),
    "INV-USER-20261014-STK-026": ("Cade Oil Rectified", 0.01, "mass_fraction", "dpg"),
    "INV-USER-20261014-STK-027": ("Sandalwood EO", 0.1, "mass_fraction", "dpg"),
    "INV-USER-20261014-STK-028": ("Javanol", 1.0, "neat", ""),
    "INV-USER-20261014-STK-029": ("Costus Olifac", 0.1, "mass_fraction", "dpg"),
    "INV-USER-20261014-STK-030": ("Clove EO (India)", 1.0, "neat", ""),
    "INV-USER-20261014-STK-031": ("Freesia HDI", 1.0, "neat", ""),
    "INV-USER-20261014-STK-032": ("Geranyl Acetate", 1.0, "neat", ""),
    "INV-USER-20261014-STK-033": ("Citronellyl Acetate", 1.0, "neat", ""),
    "INV-USER-20261014-STK-034": ("Neryl Acetate", 1.0, "neat", ""),
}
# Kenny has no neat Neroli (2026-10-15); this record holds no stock.
NEAT_NEROLI_NOT_OWNED = "INV-USER-20261014-STK-017"
# EO dilutions recorded in another solvent stay as they were.
OTHER_SOLVENT_EOS = {
    "Peppermint EO": (0.1, "volume_fraction", "ethanol"),
}
# Beta Damascone also has a neat V5 stock, which this record leaves alone.
V5_BETA_DAMASCONE_NEAT_STOCK_ID = "inventory:v5:5b2f689456cc631e984d"
V5_PARADISAMIDE_NEAT_STOCK_ID = "inventory:v5:8a702d0134e5d3f69e8b"


def _head() -> dict:
    return json.loads(inventory.CURRENT_USER_INVENTORY_OVERLAY_PATH.read_text(encoding="utf-8"))


def _stocks(identity_name: str):
    return [
        stock for stock in inventory.parse_current_inventory(unique=False)
        if stock.identity_name == identity_name
    ]


def _record(name: str) -> dict:
    (record,) = [r for r in _head()["records"] if r["canonical_name"] == name]
    return record


def test_v26_is_current_and_pinned_to_v25_and_live_inventory() -> None:
    path = inventory.CURRENT_USER_INVENTORY_OVERLAY_PATH
    assert path.name == OVERLAY_NAME
    normalized = path.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(normalized).hexdigest() == inventory.CURRENT_USER_INVENTORY_OVERLAY_SHA256
    head = _head()
    assert head["schema_version"].endswith("_v26")
    assert head["predecessor"] == {
        "path": "data/governance/inventory_user_authority_overlay_20261013_pomelo_ginger_lily_exaltolide.json",
        "normalized_text_sha256": inventory.NEW_STOCK_20261013_USER_INVENTORY_OVERLAY_SHA256,
    }
    raw = inventory.INVENTORY_PATH.read_bytes().replace(b"\r\n", b"\n")
    assert head["source"]["inventory_text_sha256"] == hashlib.sha256(raw).hexdigest()
    assert head["source"]["inventory_text_size_bytes"] == len(raw)
    assert [s["text"] for s in head["source"]["verbatim_user_statements"]] == [
        "paradisaminde is 10%",
        "You record it",
        "What about sandalwood base x3? If they aren’t in, add them along with lephalis "
        "and carophylene acetate",
        "Kephalis",
        "Add the other two woods you said were missing as well",
        "All are neat",
        "No that one is not neat",
        "Dep",
        "All the Damascones, etc stock dilution bases are in DPG",
        "As well as the EOs and absolutes",
        "Neroli 10% is from aroma&more",
        "It\u2019s not in ethanol check the web",
        "Myrrh EO and guaiacwood EO is, I can mix 10% Alpha Damascobe 10% in DPG",
        "Suederal 10% yes",
        "Yes.",
        "1. Both 2. Yes 3. about that much or more",
        "Cedrat is in inventory, Red Saffron is maxed in DPG",
        "it is mixed",
        "8. 10% 9. unknown'10. yes 11. not sure but very high ethyl benzoate smell not good\\",
        "1. yes 2. no idea, its neat 3. DPG 3. Check Sandalwood EO 10% in DPG on PW 5. the incoming "
        "one will be sweet orange, but sour version from china. 6. Yes. Javanol has both neat and 20%, . "
        "Ambretteolide is neat but you tell me if you need a solitin prepared. 7 do it",
        "I have geranyl acetate and citronellyl acetate as well",
        "Citronellal acetate is neat. Ambrettolide is neat but can be diluted if must.",
        "I have neryl acetate",
        "it is neat",
        # 2026-10-15 evening: the Tonka source, the w/w-in-DPG rule card and the
        # one-by-one bottle answers.
        "Tonka Bean Absolute 10% in DPG comes directly from PW (also diluted by PW)",
        "Load the rule",
        "I only have the 10%, the other is volume grade and not so good, and the other is tubrrlia base",
        "Yes",
        "Yes",
        "I have both",
        "Yes",
        "Neat",
        "Yes neat",
        "Yes it is neat. I also have cis jasmone neat, should I dilute it to 10% in DPG? "
        "What should I dilute it to?",
        "Add cis-3-hexenol to inventory, does Chimie need this?",
        "It is diluted to 1% In EtOH",
        "Yes, ad ye",
        "yes, it is neat",
        "YEs it is",
        "Yes",
        "Ssdiy",
        "Just remove it",
        "Leather",
        "I dont have a tuberose base, only a cheap tuberose extract with methyl benzoate smell",
        "Tell all chats that myskinrecipes chemicals arrived",
        "Sweet orange peel oil China sour",
        'Chose "Add them" on the decision card asking "Add the COA lots, CAS numbers and test dates to the '
        'MySkinRecipes stock records?"',
        "Add Alpha Irone 5% in IPM to inventory",
        "25",
        "not 5",
        "eight/eight",
        "para-acetaniole i olid",
        "add patchouli light eential oil from perfumerorld to inventory",
        "open every document and then add to inventory, add orri butter 30% in EtOH eight/.eight too",
        "50%",
        "no. the 50% one i made from mykinrecipe",
        # 20 Oct 22:08-22:12 UTC, "Check new ingredients in code": the email-sweep answers.
        "decatone neat and 10%, fir EO 10%, cahmeran i neat, ealtolide i both neat and 10%, hedione HC i neat,  "
        "magnolia floer etract i 5% in DPG, cabbage roe etract i 1% in DPG",
        "I have DMBC",
        "neaat",
        "both",
        "ye",
        "5% in DPG",
        "Make it pass the gate, it is another lavender type",
        "my dmbca i poder",
        "i have nagarmortha oil no",
        "It went in as a 10%",
        "P cresyl phenyl acetate is powder",
        "It’s made",
        "Mine is from ssdiy",
        "I have dohydrojasmone 10% DPG, IBQ 1% DPG, cis Jasmone 10% DPG, delta damascone 10% DPG",
        "Actually I have a Ambrox super 10% stock",
        # 23 Oct 15:03 UTC: the Anise EO card, "a neat bottle, the 1% in DPG, or both?" (STK-147).
        "Both",
        # 23 Oct 21:41 UTC, Good Girl Gone Bad thread: his PW Orange Flower Absolute 10% (STK-148).
        "What? I have orange flower absolute 10% in DPG from PW",
        # 25 Oct 07:33 UTC, relayed: Vetiveryl Acetate used up (STK-169).
        "i am out of vetiveryl acetate",
        # 25 Oct 08:15 UTC, rum card thread: five PW order lines he owns (STK-164 to STK-168).
        (
            "3FD00174\tEthyl Butyrate\t5\tPW-260817-03422462b, 17 Aug\tpaid, packed, store pickup\n"
            "3FG00172\tEthyl Acetoacetate\t5\tPW-260817-03422462b, 17 Aug\tsame order\n"
            "6FQ21068\tPalm Dates Base\t1\tPW-260815-120153391, 15 Aug\tpaid, shipped EMS ET787872095TH\n"
            "3LN00043\tAnisyl Acetate\t1\t260910-051700a45, 10 Sep\tpaid, shipped 11 Sep\n"
            "3LR00160\tPhenyl Ethyl Dimethyl Carbinyl Acetate\t2\t260910-051700a45, 10 Sep\tpaid, shipped 11 Sep "
            "(your stock has only the carbinol) THEE ARE IN MY INVENTORY"
        ),
        # 25 Oct 08:16 UTC: the card "Mark these 15 PerfumersWorld fruit bottles neat, as supplied?" (STK-149 to STK-163).
        "All neat",
        # 27 Oct 11:02 UTC: MySkinRecipes orders 2200410 and 2200413 from his mail (STK-170 to STK-181).
        "Stock data from msr emails and find all of the properties.",
        # 28 Oct 07:24 UTC: the three PerfumersWorld orders of 25 Oct arrived (STK-182 to STK-187).
        "PW orders have arrived",
        # 28 Oct 07:51 UTC: card tap to bring the PC-only stock of 20-21 Oct into master (STK-188).
        "After this PR",
        # 28 Oct 08:43-08:48 UTC, "Fix gaps in unused materials" thread: Undecavertol neat (STK-189),
        # Cedryl Acetate liquid (STK-190), Kenyan Myrrh tincture dosed at its starting charge (STK-191).
        "I have both neat and 1%",
        "Liquid. Also, always use good scents as a perfumery source",
        "ye",
        # 28 Oct 09:28-09:33 UTC, same thread: the group 2 bottle answers (STK-192 to STK-196).
        "hye",
        "hopee",
        "If I have it\u2019s 10:90",
        "I have a solution",
        "It\u2019s usual one",
        "PW",
        "32214-91-8",
        "Yes",
        "1 g",
        "Neat",
        "More than 2 grams",
        # 28 Oct 10:15-10:21 UTC: the group 3 bottle answers (Storax STK-197, Acetoin STK-198,
        # Ethyl Linalyl Acetate STK-199, C-9 STK-200; Azarbre and Cade go to the spine notes).
        "Storax yes continue to 4",
        "liquid",
        "ye",
        "ye",
        "both but it i i cedar amber  mell",
        "dilute",
        # 28 Oct 10:44-10:49 UTC: neat Cade still owned (STK-201); Vetikon from Simple Scents DIY
        # (spine note); Cassia supplier unknown (STK-203); Methyl Laitone 20% made from crystals
        # (STK-202); Maltol still neat powder (STK-205); Ginger Lily reads as ginger root (profile).
        "Yes",
        "It just says Vetikon, check on ssdiy",
        "I have no idea",
        "Dissolve crystals",
        "Yes",
        "Ginger root, check on msr",
        # 28 Oct 11:06-11:09 UTC: Methyl Diantilis neat (STK-206); Opoponax 50% DEP made by him
        # from PW 2QC00337 (STK-207); Costus Olifac 10% is PW's ready-made 5UW11312 (STK-029 note).
        "Neat liquid",
        "I diluted it myself, from PW",
        "Already made",
        # 28 Oct 11:20-11:21 UTC: Rum Ether neat only (STK-109 note); Damascol 10% only, so STK-025
        # retires the V5 neat row 277.
        "Neat",
        "Only 10%",
        # 28 Oct 11:27-11:28 UTC: the "Clear on order evidence" card (STK-208 to STK-219); his
        # Labdanum 10% is PW's absolute (STK-209); Hay Absolute is PW's 10% (STK-215); Spike
        # Lavender is from Chemipan (STK-216).
        "Clear on order evidence",
        "I have two right now, one is that one from PW another is from MSR",
        "Yes",
        "Chemipan",
        # 28 Oct 12:18-12:21 UTC: Octanal, Glycolierral, Black Tea Base and Buccoxime leave their
        # intake holds (STK-220 to STK-223); Aldehyde C10 and Cyclamen Aldehyde 10% (STK-224, STK-225).
        "neat",
        "neat",
        "ye",
        "I got 2 versions, yes",
        "I have both",
        "I have both",
        # 2026-10-28 12:30-12:37 UTC: Heliotropin (STK-227) and the Maple Lactone 20% row (STK-228).
        "PW",
        "It’s piperonal",
        "Use orange flower absolute freely , do suederal research, maple lactone 20% is maple laitone",
        # 2026-10-28 07:38 UTC: his closest-identity rule, applied to the China cedarwood (STK-229).
        "select the one that is the closest",
        # 2026-10-28 16:30 UTC: the older Birch Tar 1% and 10% are kept (STK-230, STK-231).
        "ye",
        # 2026-10-29 11:52 UTC: his Ambrofix Crystals are used up (STK-232).
        "ambrofi\\ i5 out",
        # 2026-10-29 12:27 UTC: his Ambrettolide is used up (STK-233).
        "I want it in, also ambrettolide is finished",
        # 2026-10-30 08:16-08:19 UTC: his Evernyl is the 10% only; no Evernyl Crystals (STK-234).
        "Remove Labdanum, my evernyl is 10%",
        "No",
        # 2026-10-30 22:09 UTC: his three ylang oils (STK-235..237).
        "I have 3 ylangs EO in my inventory",
        # 2026-10-31 04:58 UTC: engine-audit card tap, BHT 5% and the unrecorded bottles (STK-238..245).
        "All five, in order",
        # 2026-10-31 05:07 UTC: his Basil EO is neat (STK-246).
        "Mine is neat",
        # 2026-11-02 09:21 UTC: his neat Heliotropal is a liquid (STK-247).
        "Heliotropal is liquid and neat",
        # 2026-11-02 09:35 UTC: his Orris Butter 10% is used up (STK-077); the 50% stays.
        "Orris butter 10% is out, there is only orris butter 50%",
        # 2026-11-02 09:36 UTC: his 7.7% Cocoa CO2 Extract is a suspension (STK-045).
        "The 7.7% cocoa co2 bottle is a suspension",
        # 2026-11-27 07:13 UTC: Blackcurrant Absolute 10% used up (STK-040); a new Grapefruit
        # FCF bottle (STK-248) and Muscone (STK-249) arrived.
        "I have ran out of blackcurrant absolute but now have grapefruit FCF silicon and muscone "
        "in stock now. Grapefruit FCF silician and hexysalicylate is waiting for shipping.",
        # 2026-11-27 10:19 UTC: his only AAG is the 10% in DPG (STK-084); the neat bottle STK-157 is gone.
        "Also, only have AAG in 10% DPG",
        # 2026-12-02 15:01 UTC: a new Blackcurrant Absolute 10% in DPG bottle (STK-250) arrived;
        # Hexyl Salicylate and Iso E Super were already owned neat.
        "Hexyl salicylate is back in stock with iso e super and blackcurrant absolute 10%",
        # 2026-12-08 17:10 UTC: neat Exaltolide is used up (STK-251); a new bottle is on its way.
        "Exaltolide is currently out of stock, but exaltolide and ambrettolide will be in stock in 2 days.",
        # 2026-12-10 12:57 UTC: new neat Exaltolide (STK-252) and Majantol (STK-253) arrived;
        # Carbinol Muguet is the same lot as STK-180. No record change for the second message.
        "Exaltolide, carbinol muguet, and majantol is in",
        "There is no plan to buy l-carvone, Hedione HC is already in, there is only Calone 1%",
        # 2026-12-11 18:36 UTC: eight new bottles (STK-254..261); Helvetolide, Clearwood and Orange
        # Flower Absolute 10% in DPG were already owned.
        "Add globanone 50% in DPG, ambrettolide, helvetolide, clearwood, vanillin powder, ambrofix powder, "
        "allyl amyl glycolate neat, allyl caproate, orange flower absolute 10% in DPG, caramel furanone 0.03%, "
        "and ethyl maltol powder to the inventory",
        # 2026-12-11 20:19 UTC: Amber Xtreme 10% in DEP used up (STK-262).
        "There is no more Amber Xtreme",
        # 2026-12-11 22:17 UTC: Ethyl Linalool used up (STK-210 edited in place).
        "There is no more ethyl linalool",
        # 2026-12-11 22:21 UTC: Jasmine Sambac Absolute 10% in DPG used up (STK-062 edited in place).
        "There is no more jasmine sambac",
        # 2026-12-12 23:10 UTC: Habanolide used up (STK-263 retires V5 row 126).
        "There is no more Habanolide",
        # 2026-12-13 19:06 UTC: his only labdanum is 50% in ethanol (STK-264); STK-171 and STK-209
        # edited in place to not owned.
        "I only have Labdanum 50% in Ethanol",
        # 2026-12-13 20:36 UTC: PerfumersWorld Alpha Terpineol, neat as supplied (STK-265).
        "I have alpha terpineol",
        # 2026-12-13 20:38 UTC: Adoxal 10% in DPG used up (STK-035 edited in place).
        "So I need to rebuy adoxal, or whatever more luxury enhancing ingredients for this or other formulas(",
        # 2026-12-13 20:43 UTC: Nympheal and Methyl Pamplemousse 10% used up (STK-266, STK-267).
        "Replace nympheal and methyl pamplemousse, I don’t have those in my inventory anymore. Use more "
        "luxurious chemicals to replace them, and run another fable review to make sure that it will "
        "absolutely smell good and be liked by the masses.",
        # 2026-12-13 20:53 UTC: cis-3-Hexenol 10% in DPG (STK-268).
        "Tobacco abs, cis 3 hexenol is in 10% DPG, calone is in 1% DPG",
        # 2026-12-15 19:56 UTC: Habanolide, Ethyl Linalool, Furaneol 10%, Cedarwood Virginia (STK-269..272).
        "Add to inventory: cedarwood Virginia from aroma&more, ethyl linalool, Habanolide, furaneol 10%",
    ]
    superseded = [
        "INV-USER-20260830-010",
        "INV-USER-20261007-PW-023",
        "INV-USER-20260908-AHSEE-002",
        "INV-USER-20260828-005",
        "INV-USER-20260901-002",
        "INV-USER-20260906-001",
        "INV-USER-20260915-STOCK-014",
        "INV-USER-20260915-STOCK-016",
        "INV-USER-20260924-R5-018",
        "INV-USER-20260924-R5-013",
        # 2026-10-15 evening: records whose basis was unrecorded, re-issued w/w under
        # Kenny's rule, and the Tonka receipt hold.
        "INV-USER-20260915-STOCK-005",
        "INV-USER-20260915-STOCK-006",
        "INV-USER-20260915-STOCK-012",
        "INV-USER-20260828-007",
        *(f"INV-USER-20261007-PW-{n:03d}" for n in (1, 8, 21, 22, 25, 26, 27, 36, 49, 52, 53)),
        "INV-USER-20260830-009",
        "INV-USER-20260924-R5-019",
        # 2026-10-20: Orris Liquid and Alpha Irone re-issued with the PerfumersWorld documents attached.
        "INV-USER-20260905-001",
        "INV-USER-20260828-003",
        # 2026-10-20: Lavender 40/42 re-issued with its lot-receipt hold cleared (STK-137).
        "INV-USER-20260924-R5-007",
        # 2026-10-20: DMBCA re-issued as a powder (STK-138).
        "INV-USER-20261008-TOBDBCA-002",
        # 2026-10-25: the 15 PW fruit bottles leave their intake hold ("All neat", STK-149 to STK-163).
        *(f"INV-USER-20261007-PW-{n:03d}" for n in (40, 42, 28, 29, 43, 24, 46, 39, 45, 14, 13, 11, 32, 48, 35)),
        # 2026-10-25: Vetiveryl Acetate used up (STK-169).
        "INV-USER-20260924-R5-002",
        # 2026-10-27: the MySkinRecipes Hedione HC (STK-178) and Carbinol Muguet (STK-180) bottles.
        "INV-USER-20260924-R5-016",
        "INV-USER-20260908-AHSEE-001",
        # 2026-10-28: Cedryl Acetate leaves its intake hold (STK-190); Kenyan Myrrh tincture (STK-191).
        "INV-USER-20261007-PW-034",
        "INV-USER-20260915-STOCK-015",
        # 2026-10-28: C-12 Lauric leaves its intake hold, 1 g left (STK-195).
        "INV-USER-20261007-PW-015",
        # 2026-10-28: Turkish Storax tincture at its 20% starting charge (STK-197); Acetoin,
        # Ethyl Linalyl Acetate and C-9 leave their intake holds (STK-198 to STK-200).
        "INV-USER-20260915-STOCK-013",
        "INV-USER-20261007-PW-018",
        "INV-USER-20261007-PW-038",
        "INV-USER-20261007-PW-017",
        # 2026-10-28: Methyl Laitone 20% w/w from crystals (STK-202); Maltol leaves its intake
        # hold as a weighed solid (STK-205).
        "INV-USER-20260915-STOCK-003",
        "INV-USER-20261007-PW-047",
        # 2026-10-28: Methyl Diantilis leaves its intake hold (STK-206); Opoponax its receipt hold
        # (STK-207).
        "INV-USER-20261007-PW-033",
        "INV-USER-20260924-R5-010",
        # 2026-10-28: the twelve receipt holds cleared on order evidence (STK-208 to STK-219).
        "INV-USER-20261007-PW-003",
        "INV-USER-20260924-R5-008",
        "INV-USER-20260924-R5-012",
        "INV-USER-20260924-R5-009",
        "INV-USER-20261007-PW-031",
        "INV-USER-20260924-R5-005",
        "INV-USER-20260924-R5-015",
        "INV-USER-20260924-R5-006",
        "INV-USER-20260924-R5-014",
        "INV-USER-20261007-PW-019",
        "INV-USER-20261007-PW-051",
        "INV-USER-20261007-PW-037",
        # 2026-10-28: the last four PW intake holds (STK-220 to STK-223).
        "INV-USER-20261007-PW-016",
        "INV-USER-20261007-PW-030",
        "INV-USER-20261007-PW-050",
        "INV-USER-20261007-PW-041",
        # 2026-10-28: the 15 Sep "no Maple Lactone" record; that row was his Methyl Laitone 20% (STK-228).
        "INV-USER-20260915-STOCK-007",
        # 2026-10-29: the 7 Sep Ambrofix Crystals record; he has used them up (STK-232).
        "INV-USER-20260907-013",
        # 2026-10-29: the 8 Oct neat Ambrettolide record; he has used it up (STK-233).
        "INV-USER-20261008-AMBNEAT-001",
        # 2026-10-30: the 7 Sep Evernyl Crystals record; he has no crystals (STK-234).
        "INV-USER-20260907-005",
        # 2026-12-08: the 13 Oct neat Exaltolide record; he has used it up (STK-251).
        "INV-USER-20261013-NEW-003",
        # 2026-12-11: the 28 Aug Amber Xtreme 10% in DEP record; he has used it up (STK-262).
        "INV-USER-20260828-002",
        # 2026-12-13: the 8 Sep neat Nympheal and 15 Sep Methyl Pamplemousse 10% records (STK-266, STK-267).
        "INV-USER-20260908-AHSEE-005",
        "INV-USER-20260915-METHYL-PAMPLEMOUSSE-10WW-001",
    ]
    assert head["superseded_record_ids"] == superseded
    overlay = inventory.load_current_user_inventory_overlay(require_live_inventory_binding=True)
    assert [r["record_id"] for r in overlay["delta_records"]] == [
        *RECORDS,
        NEAT_NEROLI_NOT_OWNED,
        *ADDED_20261015,
        *ADDED_20261015_PM,
        *(f"INV-USER-20261014-STK-{n:03d}" for n in range(35, 273)),
    ]
    retired = {r["record_id"] for r in overlay["retired_records"]}
    assert set(superseded) <= retired
    live = {r["record_id"] for r in overlay["records"]}
    assert not live & set(superseded)
    assert overlay["policy"]["compounding_authorized"] is False
    assert overlay["policy"]["formula_rebase_authorized"] is False
    assert overlay["policy"]["safety_or_release_asserted"] is False


@pytest.mark.parametrize(
    "record_id,expected",
    [*RECORDS.items(), *ADDED_20261015.items(), *ADDED_20261015_PM.items()],
)
def test_each_material_is_one_execution_ready_stock(record_id: str, expected: tuple) -> None:
    name, fraction, basis, carrier = expected
    stocks = [
        stock for stock in _stocks(name)
        if stock.dilution == pytest.approx(fraction) and stock.status == "owned"
    ]
    assert len(stocks) == 1
    stock = stocks[0]
    assert stock.status == "owned"
    assert stock.dilution == pytest.approx(fraction)
    assert (stock.fraction_basis, stock.carrier) == (basis, carrier)
    assert stock.execution_ready is True
    assert stock.execution_hold_reason == ""
    assert stock.stock_id.startswith("inventory:user-20261014:")
    assert stock.authority == inventory.STOCK_CORRECTIONS_20261014_USER_INVENTORY_AUTHORITY
    assert stock.source_ref == f"data/governance/{OVERLAY_NAME}#{record_id}"


def test_paradisamide_v5_neat_stock_is_replaced() -> None:
    ids = {stock.stock_id for stock in _stocks("Paradisamide")}
    assert V5_PARADISAMIDE_NEAT_STOCK_ID not in ids
    limits = _record("Paradisamide")["authority_limits"]
    assert limits["fraction_from_user_message"] is True
    assert limits["basis_and_carrier_are_project_defaults"] is True


def test_damascone_dilutions_replace_their_v5_stocks_and_keep_the_neat_one() -> None:
    beta = {(stock.dilution, stock.stock_id.split(":")[1]) for stock in _stocks("Beta Damascone")}
    assert beta == {(1.0, "v5"), (0.1, "user-20261014")}
    assert V5_BETA_DAMASCONE_NEAT_STOCK_ID in {stock.stock_id for stock in _stocks("Beta Damascone")}
    assert [stock.dilution for stock in _stocks("Damascenone")] == [0.01]
    for name in ("Beta Damascone", "Damascenone"):
        limits = _record(name)["authority_limits"]
        assert limits["carrier_from_user_message"] is True
        assert limits["basis_is_project_default"] is True


@pytest.mark.parametrize("name,expected", list(OTHER_SOLVENT_EOS.items()))
def test_eo_dilutions_in_another_solvent_are_unchanged(name: str, expected: tuple) -> None:
    fraction, basis, carrier = expected
    (stock,) = [s for s in _stocks(name) if s.dilution == pytest.approx(fraction)]
    assert (stock.fraction_basis, stock.carrier) == (basis, carrier)
    assert not stock.stock_id.startswith("inventory:user-20261014:")


def test_neroli_10pct_is_aroma_and_more_in_jojoba_not_ethanol() -> None:
    record = _record("Neroli EO")
    assert record["supplier_product"]["supplier"] == "Aroma & More"
    assert record["authority_limits"]["user_said_not_ethanol"] is True
    assert not [s for s in _stocks("Neroli EO") if s.carrier == "ethanol"]


def test_alpha_damascone_10pct_is_owned_once_mixed() -> None:
    # 14 Oct "I can mix 10% Alpha Damascone" was not ownership; 15 Oct "it is mixed" is.
    owned = sorted(s.dilution for s in _stocks("Alpha Damascone") if s.status == "owned")
    assert owned == [pytest.approx(0.1), 1.0]


def test_caryophyllene_acetate_carrier_is_kennys_dep() -> None:
    limits = _record("Caryophyllene Acetate")["authority_limits"]
    assert limits["carrier_from_user_message"] is True
    assert limits["fraction_and_basis_from_prior_user_stock_record"] is True


@pytest.mark.parametrize("name", ["Sandalwood Base X3", "Kephalis", "Cedroxyde", "Hindinol"])
def test_woods_are_neat_by_kennys_word(name: str) -> None:
    assert _record(name)["authority_limits"]["fraction_basis_from_user_message"] is True


@pytest.mark.parametrize("name", ["Cedroxyde", "Hindinol"])
def test_added_woods_assert_no_supplier_or_quantity(name: str) -> None:
    limits = _record(name)["authority_limits"]
    assert limits["supplier_asserted"] is False
    assert limits["remaining_quantity_asserted"] is False


def test_sandalwood_base_requirement_row_is_owned() -> None:
    rows = [
        row for row in inventory.materialize_current_inventory().requirements
        if row.source_row == 220
    ]
    assert rows
    assert {row.disposition for row in rows} == {"OWNED"}


@pytest.mark.parametrize(
    "record_id,expected",
    [*RECORDS.items(), *ADDED_20261015.items(), *ADDED_20261015_PM.items()],
)
def test_preflight_resolves_each_stock(record_id: str, expected: tuple) -> None:
    name, fraction, basis, carrier = expected
    (stock,) = [
        s for s in _stocks(name)
        if s.dilution == pytest.approx(fraction) and s.status == "owned"
    ]
    check = _dilution_consistency_check(
        {
            "ingredients_ul": {name: 50.0},
            "dilutions": {name: fraction},
            "stock_specs": {
                name: {"fraction": fraction, "fraction_basis": basis, "carrier": carrier, "declared": True}
            },
        }
    )
    assert check.status == "PASS"
    assert check.data["issues"] == []
    assert check.data["resolved_stock_specs"][name]["stock_id"] == stock.stock_id


@pytest.mark.parametrize(
    "mutate",
    [
        lambda c: c["records"][0]["stock"].__setitem__("fraction", 1.0),
        lambda c: c["records"][2]["stock"].__setitem__("carrier", "dpg"),
        lambda c: c["source"]["verbatim_user_statements"][7].__setitem__("text", "DPG"),
        lambda c: c["predecessor"].__setitem__("normalized_text_sha256", "0" * 64),
        lambda c: c["records"][4].__setitem__("record_id", "INV-USER-20261013-NEW-001"),
        lambda c: c["superseded_record_ids"].append("INV-USER-NOT-A-RECORD"),
    ],
    ids=["fraction", "carrier", "statement", "predecessor_hash", "reused_id", "superseded_missing"],
)
def test_v26_loader_rejects_mutation(mutate) -> None:
    candidate = copy.deepcopy(_head())
    mutate(candidate)
    with pytest.raises(inventory.InventoryAuthorityError):
        inventory._load_20261014_stock_corrections_successor(
            candidate, require_live_inventory_binding=False
        )


def test_v26_loader_rejects_kephalis_disagreeing_with_receipt() -> None:
    """The exact-hash check is the first guard; the receipt check must also hold on its own."""
    candidate = copy.deepcopy(_head())
    candidate["records"][3]["received_quantity_g"] = "50"
    encoded = (json.dumps(candidate, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    sha = hashlib.sha256(encoded).hexdigest()
    original = inventory.CURRENT_USER_INVENTORY_OVERLAY_SHA256
    try:
        inventory.CURRENT_USER_INVENTORY_OVERLAY_SHA256 = sha
        with pytest.raises(inventory.InventoryAuthorityError, match="source receipt"):
            inventory._load_20261014_stock_corrections_successor(
                candidate, require_live_inventory_binding=False
            )
    finally:
        inventory.CURRENT_USER_INVENTORY_OVERLAY_SHA256 = original


def test_neat_neroli_is_not_owned_and_only_the_jojoba_stock_remains() -> None:
    (record,) = [r for r in _head()["records"] if r["record_id"] == NEAT_NEROLI_NOT_OWNED]
    assert record["state"] == "NOT_OWNED"
    assert record["stock"] is None
    assert record["source_quote"] == "Yes."
    owned = [s for s in _stocks("Neroli EO") if s.status == "owned"]
    assert [(s.dilution, s.fraction_basis, s.carrier) for s in owned] == [
        (pytest.approx(0.1), "mass_fraction", "jojoba")
    ]
    (row,) = [
        r for r in inventory.materialize_current_inventory().requirements
        if r.source_row == 180
    ]
    assert row.disposition == "GAP"
    assert "NO NEAT NEROLI" in row.status


def test_aurantiol_ten_percent_dpg_and_neat_bottle_both_carry_his_word() -> None:
    owned = sorted(
        (s.dilution, s.fraction_basis, s.carrier, s.stock_id.split(":")[1])
        for s in _stocks("Aurantiol") if s.status == "owned"
    )
    assert owned == [
        (pytest.approx(0.1), "mass_fraction", "dpg", "user-20261014"),
        (1.0, "neat", "", "user-20261014"),
    ]


def test_damascol_is_ten_percent_only_and_javanol_keeps_its_other_bottle() -> None:
    # 28 Oct 2026, Kenny: "Only 10%"; STK-025 retires the V5 neat Damascol row (277).
    damascol = sorted((s.dilution, s.stock_id.split(":")[1]) for s in _stocks("Damascol") if s.status == "owned")
    assert damascol == [(pytest.approx(0.1), "user-20261014")]
    javanol = sorted((s.dilution, s.carrier) for s in _stocks("Javanol") if s.status == "owned")
    assert javanol == [(pytest.approx(0.2), "dpg"), (1.0, "")]
    (row,) = [r for r in inventory.materialize_current_inventory().requirements if r.source_row == 149]
    assert row.disposition == "OWNED"


def test_unknown_species_and_plant_part_are_not_asserted() -> None:
    sandalwood = _record_by_id("INV-USER-20261014-STK-027")
    assert sandalwood["authority_limits"]["botanical_species_asserted"] is False
    assert sandalwood["authority_limits"]["sku_from_catalogue_match_not_user"] is True
    assert "not stated" in sandalwood["supplier_product"]["botanical_species"]
    clove = _record_by_id("INV-USER-20261014-STK-030")
    assert clove["authority_limits"]["plant_part_asserted"] is False
    assert clove["authority_limits"]["eugenol_content_asserted"] is False


def test_freesia_hdi_is_owned_as_perfumersworld_freesia_hdl() -> None:
    (stock,) = [s for s in _stocks("Freesia HDI") if s.status == "owned"]
    record = _record_by_id("INV-USER-20261014-STK-031")
    assert record["aliases"] == ["Freesia HDL"]
    assert record["supplier_product"] == {"supplier": "PerfumersWorld", "product_name": "Freesia HDL"}
    check = _dilution_consistency_check(
        {
            "ingredients_ul": {"Freesia HDI": 20.0},
            "dilutions": {"Freesia HDI": 1.0},
            "stock_specs": {"Freesia HDI": {"fraction": 1.0, "fraction_basis": "neat", "carrier": "", "declared": True}},
        }
    )
    assert check.status == "PASS"
    assert check.data["resolved_stock_specs"]["Freesia HDI"]["stock_id"] == stock.stock_id


def _record_by_id(record_id: str) -> dict:
    (record,) = [r for r in _head()["records"] if r["record_id"] == record_id]
    return record


def test_kenny_stock_forms_of_2_nov_2026() -> None:
    # "Heliotropal is liquid and neat"; "Orris butter 10% is out, there is only orris butter 50%";
    # "The 7.7% cocoa co2 bottle is a suspension" (Dior Homme Parfum thread, 2 Nov 2026).
    stocks = {stock.name: stock for stock in inventory.materialize_current_inventory().stocks if stock.status == "owned"}
    assert stocks["Heliotropal"].physical_form == "liquid" and stocks["Heliotropal"].fraction_basis == "neat"
    assert "Orris Concrete Orris Butter" not in stocks
    assert stocks["Orris Butter 50% in EtOH"].dilution == 0.5
    assert stocks["Cocoa CO2 Extract 7.7%"].physical_form == "suspension"
