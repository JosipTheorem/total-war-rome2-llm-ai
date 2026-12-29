"""ROME II rules read from the game's own data and engine: walls, building levels, recruit places, mercenaries."""
from __future__ import annotations

import array
import unittest
from unittest import mock

from ai_agent.faction_ai import briefing as briefing_mod
from ai_agent.faction_ai import executor, run_turn, terrain_map, topology
from bridge import recruitment


class _Packs:
    """Stands in for PackSet: serves already parsed rows instead of pack files."""

    def __init__(self, tables):
        self.tables = tables

    def table(self, name, _parse):
        return self.tables[name]


class BuildingLevelTests(unittest.TestCase):
    def test_walls_come_from_the_hidden_effect_not_from_the_name(self):
        def level(key, chain, number, turns, cost):
            return (key, chain, number, 0, 0, turns, cost) + (0,) * 30

        levels = recruitment.building_levels(_Packs({
            "building_effects_junction": [("greek_city_1", "rom_hidden_walls_15m"), ("big_wall_shop", "rom_income")],
            "building_levels": [level("greek_city_1", "greek_city", 0, 2, 900), level("big_wall_shop", "shop", 1, 3, 1200)],
        }))
        self.assertEqual(levels["greek_city_1"], ("greek_city", 0, 900, 2, True))
        self.assertEqual(levels["big_wall_shop"], ("shop", 1, 1200, 3, False))


class SeaCrossingTests(unittest.TestCase):
    def test_move_across_the_sea_names_the_boarding_tile(self):
        briefing = {"turn": 8, "campaign_name": "main_rome", "our_faction": {
            "key": "rom_carthage", "treasury": 0, "regions": [],
            "armies": [{"cqi": 12, "region_key": "rom_africa_zeugitana", "unit_count": 10, "x": 277, "y": 275,
                        "movement_remaining_pct": 100, "can_move": True}]}}
        sea = mock.Mock(**{"is_open_sea.return_value": False, "is_water.return_value": False})
        with mock.patch.object(executor, "check_cross_sea_embark", return_value=(True, (282, 277))), \
                mock.patch.object(executor, "snap_passable_tile", side_effect=lambda _map, tile: tile):
            valid, rejected = executor.validate_orders(
                [{"type": "move_army", "cqi": 12, "x": 297, "y": 300}], briefing, terrain_map=sea)
        self.assertEqual(valid, [])
        self.assertIn("(282, 277)", rejected[0]["reason"])

    def test_absurd_land_detour_counts_as_sea_but_a_moderate_one_does_not(self):
        def strait(bridge_row):  # two coasts, sea in between, joined by land only at bridge_row
            rows = [[1 if 20 <= x < 24 and y != bridge_row else 0 for x in range(44)] for y in range(200)]
            tiles = [terrain_map.build_raw_tile(cgt=31, pf_class=c, land_passable=not c, is_sea=bool(c))
                     for row in rows for c in row]
            return terrain_map.TerrainMap(44, 200, array.array("H", tiles), pf_width=44, pf_height=200)

        for bridge_row, across_the_sea in ((20, False), (190, True)):
            with self.subTest(bridge_row=bridge_row):
                self.assertEqual(terrain_map._land_reaches(strait(bridge_row), (17, 10), (27, 10)), not across_the_sea)


class RecruitLimitTests(unittest.TestCase):
    def orders(self, region, options, slots, keys):
        briefing = {"turn": 2, "our_faction": {
            "key": "rom_rome", "treasury": 50000, "regions": [{"key": "rom_italia_latium"}],
            "armies": [{"cqi": 3, "region_key": region, "unit_count": 10, "x": 10, "y": 10,
                        "recruit_slots": slots, "recruit_options": options}],
        }}
        return executor.validate_orders([{"type": "recruit_unit", "cqi": 3, "unit_key": k} for k in keys], briefing)

    def test_engine_slots_replace_the_fixed_limit_of_three(self):
        valid, rejected = self.orders("rom_italia_latium", [{"unit_key": "Rom_Leves", "cost": 180}], 6, ["Rom_Leves"] * 7)
        self.assertEqual((len(valid), len(rejected)), (6, 1))

    def test_mercenaries_are_hired_abroad_up_to_their_stock_and_use_no_slot(self):
        merc = {"unit_key": "Mer_Ita_Spear", "cost": 148, "instant": True, "mercenary": True, "stock": 1}
        valid, rejected = self.orders("rom_etruria", [merc, {"unit_key": "Rom_Leves", "cost": 180}], 2,
                                      ["Mer_Ita_Spear", "Mer_Ita_Spear", "Rom_Leves"])
        self.assertEqual([o["unit_key"] for o in valid], ["Mer_Ita_Spear"])
        self.assertIn("only 1", rejected[0]["reason"])
        self.assertIn("not in a friendly", rejected[1]["reason"])

    def test_armies_in_one_province_share_places_and_mercenaries(self):
        merc = {"unit_key": "Mer", "cost": 100, "instant": True, "mercenary": True, "stock": 1}
        army = {"region_key": "a", "unit_count": 10, "recruit_slots": 2,
                "recruit_options": [merc, {"unit_key": "Leves", "cost": 100}]}
        briefing = {"turn": 2, "our_faction": {
            "key": "rom_rome", "treasury": 50000,
            "regions": [{"key": "a", "province": "p"}, {"key": "b", "province": "p"}, {"key": "c", "province": "q"}],
            "armies": [{**army, "cqi": 1}, {**army, "cqi": 2, "region_key": "b"}, {**army, "cqi": 3, "region_key": "c"}]}}
        orders = [{"type": "recruit_unit", "cqi": c, "unit_key": k} for c in (1, 2, 3) for k in ("Leves", "Leves", "Mer")]
        valid, _ = executor.validate_orders(orders, briefing)
        self.assertEqual([(o["cqi"], o["unit_key"]) for o in valid],
                         [(c, k) for c in (1, 3) for k in ("Leves", "Leves", "Mer")])

    def test_recruits_from_an_earlier_step_count_towards_twenty(self):
        briefing = {"turn": 2, "our_faction": {
            "key": "rom_rome", "treasury": 50000, "regions": [{"key": "a"}],
            "armies": [{"cqi": 1, "region_key": "a", "unit_count": 17, "recruit_slots": 5,
                        "recruit_options": [{"unit_key": "Leves", "cost": 100}]}]}}
        valid, _ = executor.validate_orders([{"type": "recruit_unit", "cqi": 1, "unit_key": "Leves"}] * 4, briefing,
                                            recruits_already_queued={1: 2})
        self.assertEqual(len(valid), 1)

    def test_hired_mercenaries_are_not_still_in_the_queue(self):
        def ack(message):
            return {"type": "recruit_unit", "ok": True, "message": message, "after": {"character": {"cqi": 1}}}

        queued = {}
        run_turn._count_recruits([{"actions": [ack("mercenaries hired Mer cost=100"), ack("native recruit Leves")]}], queued)
        self.assertEqual(queued, {1: 1})


class FleetInPortTests(unittest.TestCase):
    def test_a_fleet_enters_an_owned_port_and_is_offered_ships_there(self):
        regions = [{"key": "port", "x": 50, "y": 50, "has_port": True}, {"key": "inland", "x": 90, "y": 50}]
        briefing = {"turn": 2, "our_faction": {"key": "rom_rome", "treasury": 9000, "regions": regions, "armies": [
            {"cqi": 1, "is_navy": True, "is_at_sea": True, "unit_count": 5, "x": 10, "y": 50, "can_move": True,
             "stance": "DEFAULT", "movement_remaining_pct": 100}]}}
        valid, _ = executor.validate_orders([{"type": "enter_settlement", "cqi": 1, "target_region_key": "port"}], briefing)
        self.assertEqual((valid[0]["target_region_key"], valid[0]["join_settlement"]), ("port", True))
        _, rejected = executor.validate_orders([{"type": "enter_settlement", "cqi": 1, "target_region_key": "inland"}], briefing)
        self.assertIn("has a port", rejected[0]["reason"])

        faction = {"key": "rom_rome",
                   "characters": [{"cqi": 1, "x": 52, "y": 50, "in_port": True, "in_settlement": True, "garrison_region": "port"}],
                   "forces": [{"general_cqi": 1, "is_navy": True, "units": []}]}
        armies = briefing_mod._extract_mobile_armies(faction, {})
        self.assertEqual(armies[0]["region_key"], "port")
        briefing_mod._attach_recruit_options(armies, recruit_pools_by_cqi={1: [{"key": "Ship", "cost": 300, "slots": 2}]},
                                             own_region_keys={"port"}, db_units={}, treasury=9000)
        self.assertEqual([o["unit_key"] for o in armies[0]["recruit_options"]], ["Ship"])


class WallTextTests(unittest.TestCase):
    def test_topology_trusts_the_games_own_wall_data(self):
        self.assertTrue(topology._detect_walled({"slots": [{"building": {"key": "barb_city_1", "walls": True}}]}))
        self.assertFalse(topology._detect_walled({"slots": [{"building": {"key": "x_city_2", "walls": False}}]}))


if __name__ == "__main__":
    unittest.main()
