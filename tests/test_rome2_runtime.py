"""Offline ROME II process and disposable-session checks."""
import inspect
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from ai_agent.faction_ai import watch_turns as watcher
from game_controler import launch_rome2 as launch, rome2_paths


class Rome2RuntimeTests(unittest.TestCase):
    def test_existing_disposable_is_never_overwritten_or_loaded_directly(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(launch, "save_dir", return_value=Path(tmp)):
            original = Path(tmp) / "Rome.save"
            previous = Path(tmp) / "llm_test_Rome.save"
            original.write_bytes(b"first")
            previous.write_bytes(b"later")
            for source in (original, previous):
                copy = Path(tmp) / launch.make_disposable_save(source.name)
                self.assertNotIn(copy, (original, previous))
                self.assertEqual(copy.read_bytes(), source.read_bytes())
            self.assertEqual(previous.read_bytes(), b"later")

    def test_rome_demolition_uses_queued_project(self):
        from ai_agent.faction_ai.executor import build_state_writer_batches
        order = dict(type="dismantle_building", region_key="rom_italia_samnium",
                     slot_index=2, slot_name="secondary")
        for faction, expected in (("rom_rome", "dismantle_building"),
                                  ("mk_fact_scotland", "instantly_dismantle_building")):
            batches = build_state_writer_batches([order], faction, mid_turn=True)
            self.assertEqual(batches[0]["actions"], [dict(order, type=expected, faction_key=faction)])

    def test_snapshot_is_read_again_after_a_sharing_violation(self):
        from ai_agent.faction_ai import run_turn
        real, busy = Path.open, [True]

        def open_busy_once(path, *args, **kwargs):
            if path.name == "state.json" and busy:
                busy.clear()
                raise PermissionError("busy")
            return real(path, *args, **kwargs)

        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "state.json").write_text('{"request_id": "token"}', encoding="utf-8")
            with mock.patch.object(run_turn.app_paths, "state_reader_dir", return_value=Path(tmp)), \
                 mock.patch.object(run_turn.uuid, "uuid4", return_value=mock.Mock(hex="token")), \
                 mock.patch.object(Path, "open", open_busy_once):
                run_turn._ORIG_REFRESH_LIVE_STATE(timeout=0.5)
        self.assertFalse(busy)

    def test_native_rival_terms_and_consent_boundary(self):
        from ai_agent.faction_ai.executor import validate_orders
        view = {"our_faction": {"key": "emp_antony", "treasury": 123},
                "player_faction_key": "emp_octavian",
                "notable_factions": [{"key": k} for k in ("emp_egypt", "emp_octavian")]}
        cancel = dict(type="break_treaty", target_faction_key="emp_egypt", treaty="military_alliance")
        valid, rejected = validate_orders([cancel], view)
        self.assertFalse(valid)
        self.assertIn("to cancel", rejected[0]["reason"])
        order = dict(type="propose_deal", target_faction_key="emp_egypt", offer_gold=123)
        for term in ("payments", "non_aggression_pact", "defensive_alliance", "military_alliance", "military_access"):
            valid, rejected = validate_orders([dict(order, actions=[term])], view)
            self.assertFalse(rejected)
            self.assertEqual(valid[0]["offer_gold"], 123)
        # The player answers in the game's own window.
        self.assertTrue(validate_orders([dict(order, actions=["payments"], target_faction_key="emp_octavian")], view)[0])
        for override in (dict(offer_gold=124), dict(demand_gold=10), dict(actions=["peace", "trade_agreement"]),
                         dict(actions=["non_aggression_pact", "defensive_alliance"])):
            self.assertFalse(validate_orders([dict(order, actions=["payments"]) | override], view)[0])
        package = ["trade_agreement", "military_access", "defensive_alliance"]
        self.assertEqual(validate_orders([dict(order, actions=package)], view)[0][0]["actions"], package)

    def test_package_is_indivisible_and_failed_break_blocks_war(self):
        from ai_agent.faction_ai.executor import validate_orders
        target = "rom_massilia"
        other = {"key": target, "can_trade": True}
        view = {"our_faction": {"key": "rom_aedui", "treasury": 123}, "notable_factions": [other]}
        terms = ["non_aggression_pact", "trade_agreement", "payments"]
        deal = dict(type="propose_deal", target_faction_key=target, actions=terms, offer_gold=123)
        self.assertEqual(validate_orders([deal], view)[0][0]["actions"], terms)
        other["can_trade"] = False
        self.assertFalse(validate_orders([deal], view)[0])
        other.update(can_trade=True, treaties_with_us=["non_aggression_pact"])
        self.assertFalse(validate_orders([deal], view)[0])
        for held, treaty, action in (
            ("non_aggression_pact", "nap", "force_break_non_aggression_pact"),
            ("defensive_alliance", "defensive_alliance", "force_break_defensive_alliance"),
            ("military_alliance", "military_alliance", "force_break_military_alliance"),
            ("military_alliance", "alliance", "force_break_alliance"),
        ):
            other["treaties_with_us"] = [held]
            orders = [dict(type="declare_war", target_faction_key=target),
                      dict(type="break_treaty", target_faction_key=target, treaty=treaty)]
            valid, rejected = validate_orders(orders, view)
            self.assertFalse(rejected)
            self.assertEqual([o["type"] for o in valid], ["break_treaty", "declare_war"])
            self.assertEqual(valid[0]["state_writer_type"], action)
        # An unusable cancellation must not let the dependent war through.
        orders[1]["treaty"] = "trade_agreement"
        self.assertFalse(validate_orders(orders, view)[0])

    def test_commander_cost_and_protected_armies(self):
        from ai_agent.faction_ai.executor import validate_orders
        candidate = dict(index=0, character_cqi=0, cost=550, flags=0)
        army = dict(cqi=18)
        own = dict(key="emp_antony", treasury=550, armies=[army],
                   force_management={"candidates": [candidate]})
        orders = [dict(type="appoint_general", cqi=18, candidate_index=0)]
        valid, rejected = validate_orders(orders, {"our_faction": own})
        self.assertFalse(rejected)
        self.assertEqual(valid[0]["cost"], 550)
        for flag in ("is_faction_leader", "is_besieging", "is_navy"):
            army[flag] = True
            self.assertFalse(validate_orders(orders, {"our_faction": own})[0])
            del army[flag]
        own["treasury"] = 549
        self.assertFalse(validate_orders(orders, {"our_faction": own})[0])

    def test_fresh_campaign_launch(self):
        from campaign_data.launcher import app, profiles
        raw = app._profile_template("vanilla-codex")
        for label, (campaign, player) in rome2_paths.NEW_CAMPAIGNS.items():
            rival = profiles.starter_rival(raw, label)
            self.assertTrue(rival and rival != player)
            profile = profiles.resolve_profile(dict(raw, save_name=label, watched=[rival]))
            cmd = launch.build_launch_command(Path("game"), profile.save_name)
            self.assertEqual(cmd[1:6], ["game_startup_mode", "campaign", campaign, player, ";"])
            self.assertIsNone(profiles.starter_rival(dict(raw, watched=["rom_iceni"]), label))
            self.assertIsNone(profiles.starter_rival(dict(raw, factions={rival: {}}), label))
            with self.assertRaises(ValueError):
                profiles.resolve_profile(dict(raw, save_name=label + ";"))
        self.assertEqual(launch.build_launch_command(Path("game"), "sample.save")[2], "campaign_load")

    def test_watched_offer_consent_is_bound_to_request(self):
        from ai_agent.faction_ai.executor import resolve_rome2_deals
        def decide(offer, *, write_response_file):
            self.assertFalse(write_response_file)
            self.assertEqual(offer["recipient"], "gaul_aedui")
            self.assertEqual(offer["proposer"], "gaul_arverni")
            self.assertEqual(offer["offer_gold"], 200)
            return {"request_id": offer["request_id"], "accept": True}

        action = dict(type="propose_deal", faction_key="gaul_arverni",
                      target_faction_key="gaul_aedui", actions="peace,payments", offer_gold=200)
        other = dict(action, target_faction_key="gaul_rome")
        batches = [{"actions": [action, other]}]
        args = (batches, "gaul_arverni", {"gaul_aedui", "gaul_arverni"})
        resolve_rome2_deals(*args, decide)
        self.assertIs(action["rome2_consent"], True)
        self.assertNotIn("rome2_consent", other)
        for response in (None, {"request_id": "wrong", "accept": True}):
            resolve_rome2_deals(*args, lambda *a, **kw: response)
            self.assertIs(action["rome2_consent"], False)

    def test_bridge_install_refuses_foreign_pack_and_mod_list(self):
        from bridge import install
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(install, "is_rome2_running", return_value=False):
            root = Path(tmp)
            (root / "data").mkdir()
            pack = root / "data" / install.PACK_NAME
            mods = root / install.MOD_LIST_NAME
            pack.write_bytes(b"foreign")
            for operation in (install.install, install.uninstall):
                with self.assertRaises(RuntimeError):
                    operation(root)
                self.assertEqual(pack.read_bytes(), b"foreign")
            pack.unlink()
            mods.write_bytes(b"other mods")
            with self.assertRaises(RuntimeError):
                install.install(root)
            self.assertEqual(mods.read_bytes(), b"other mods")
            self.assertFalse(pack.exists())

    def test_bridge_failure_restores_config_and_loose_files(self):
        from bridge import install
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(install, "is_rome2_running", return_value=False):
            root = Path(tmp)
            ipc = root / install.IPC_DIR_NAME
            (ipc / "lua").mkdir(parents=True)
            cfg = ipc / "config.lua"
            cfg.write_bytes(b"previous")
            generated = ipc / "lua" / "recruitment.lua"

            def partial_install(game_root):
                cfg.write_bytes(b"replacement")
                generated.write_bytes(b"partial")
                raise OSError("simulated failure")

            with mock.patch.object(install, "build_bridge_pack", return_value=b"test"), mock.patch.object(
                install, "install_live_lua", side_effect=partial_install
            ), self.assertRaisesRegex(OSError, "simulated failure"):
                install.install(root)
            self.assertEqual(cfg.read_bytes(), b"previous")
            self.assertFalse(generated.exists())

    def test_watcher_process_default(self):
        check = inspect.signature(watcher.watch_turns).parameters["is_running_fn"].default
        with mock.patch.object(watcher.lc_mod, "is_process_running", return_value=True) as running:
            self.assertTrue(check())
            running.assert_called_once_with("Rome2.exe")

    def test_rome_install_is_independent_of_attila(self):
        with mock.patch.dict(os.environ, {"ROME2_GAME_ROOT": '"Rome II"', "ATTILA_GAME_ROOT": "Attila"}):
            self.assertEqual(rome2_paths.default_game_root(), Path("Rome II"))
            self.assertEqual(launch.EXPECTED_STEAM_APPID, "214950")

    def test_restore_only_removes_new_owned_save(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(launch, "is_rome2_running", return_value=False):
            root = Path(tmp)
            saves = root / "save_games"
            saves.mkdir()
            backup = root / "backup"
            (backup / "save_games").mkdir(parents=True)
            existing = "llm_test_existing.save"
            (backup / "save_games" / existing).write_bytes(b"original")
            for name in (existing, "llm_test_other.save", "llm_test_created.save"):
                (saves / name).write_bytes(b"new")
            with mock.patch.object(launch, "user_data_dir", return_value=root), mock.patch.object(
                launch, "save_dir", return_value=saves
            ):
                for name in (None, existing, "../llm_test_other.save", "llm_test_created.save"):
                    (backup / "manifest.json").write_text(json.dumps({"disposable_save": name}))
                    launch.restore_user_data(backup)
                    self.assertEqual((saves / existing).read_bytes(), b"original")
                    self.assertTrue((saves / "llm_test_other.save").exists())
                    self.assertEqual((saves / "llm_test_created.save").exists(), name != "llm_test_created.save")

    def test_backup_takes_only_the_chosen_and_automatic_saves(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "save_games").mkdir()
            for name in ("Mine.save", "Other.save", "auto_save.save", "Quick Save.save"):
                (root / "save_games" / name).write_bytes(b"x")
            with mock.patch.object(launch, "user_data_dir", return_value=root), mock.patch.object(
                launch, "save_dir", return_value=root / "save_games"
            ), mock.patch.object(launch, "BACKUP_ROOT", root / "backups"):
                backup = launch.backup_user_data("1", "Mine.save")
            self.assertEqual({p.name for p in (backup / "save_games").iterdir()},
                             {"Mine.save", "auto_save.save", "Quick Save.save"})

    def test_only_marked_backups_are_pruned(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(launch, "BACKUP_ROOT", Path(tmp)):
            for number in range(8):
                folder = Path(tmp) / str(number)
                folder.mkdir()
                (folder / "manifest.json").write_text(json.dumps({"auto_prune": number > 0}))
            launch.prune_backups()
            self.assertEqual({p.name for p in Path(tmp).iterdir()}, {"0", "3", "4", "5", "6", "7"})

    def test_only_a_normal_quit_counts_as_clean_exit(self):
        for code, dumps, clean in ((0, [], True), (1, [], False), (0, ["crash"], False)):
            with mock.patch.object(launch, "recent_crash_dumps", return_value=dumps), mock.patch.object(
                launch, "mark_clean_exit"
            ) as mark:
                launch._note_clean_exit(mock.Mock(wait=mock.Mock(return_value=code)), Path("."), 0.0)
                self.assertEqual(mark.called, clean)

    def test_stop_ends_the_wait_for_the_campaign(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(InterruptedError):
            launch.wait_for_bridge(Path(tmp), 0, 60, mock.Mock(side_effect=InterruptedError))

    def test_save_name_warning_covers_divide_et_impera(self):
        from campaign_data.launcher import profiles
        self.assertTrue(profiles.save_mod_mismatch_warning("DEI_Rome.save", "vanilla"))
        self.assertTrue(profiles.save_mod_mismatch_warning("Rome vanilla.save", "dei"))
        for name, family in (("DEI_Rome.save", "dei"), ("Deiotarus.save", "vanilla"), ("DEI.save", "custom"), (None, "vanilla")):
            self.assertIsNone(profiles.save_mod_mismatch_warning(name, family))


    def test_updated_or_removed_mod_needs_a_new_setup(self):
        from bridge import mods
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(mods, "_selection_file", return_value=Path(tmp) / "mods.json"):
            self.assertTrue(mods.selection_unchanged())
            pack = Path(tmp) / "a.pack"
            pack.write_bytes(b"1")
            mods.select([pack])
            self.assertTrue(mods.selection_unchanged())
            pack.write_bytes(b"22")
            self.assertFalse(mods.selection_unchanged())
            pack.unlink()
            mods.select([pack])
            self.assertFalse(mods.selection_unchanged())

    def test_immune_faction_sees_no_desert_or_snow_attrition(self):
        import array
        from ai_agent.faction_ai import terrain_map as tm
        tiles = array.array("H", [tm.CGT_DESERT | tm.BIT_LAND_PASSABLE, tm.CGT_TUNDRA | tm.BIT_LAND_PASSABLE])
        grid = tm.TerrainMap(2, 1, tiles)
        table = {"rom_carthage": frozenset({"desert"}), "rom_suebi": frozenset({"snow"})}
        with mock.patch.object(tm, "_rome2_immunities", return_value=table):
            for key, desert, snow in (("rom_rome", True, True), ("rom_carthage", False, True), ("rom_suebi", True, False)):
                view = {"season": 3, "our_faction": {"key": key}}
                self.assertEqual(tm.exposed_move_tile(grid, view, (0, 0)), desert or key == "rom_rome", key)
                self.assertEqual(tm.exposed_move_tile(grid, view, (1, 0)), snow, key)

    def test_map_for_an_immune_faction_has_no_desert_marks(self):
        import array
        from ai_agent.faction_ai import terrain_map as tm
        grid = tm.TerrainMap(40, 40, array.array("H", [tm.CGT_DESERT | tm.BIT_LAND_PASSABLE] * 1600))
        table = {"rom_carthage": frozenset({"desert"})}
        with mock.patch.object(tm, "_rome2_immunities", return_value=table):
            for key, marked in (("rom_rome", True), ("rom_carthage", False)):
                view = {"our_faction": {"key": key, "armies": [{"cqi": 1, "x": 20, "y": 20, "unit_count": 5}]},
                        "notable_factions": [{"key": "rom_x", "stance": "at_war", "nearby_armies": [
                            {"cqi": 2, "x": 23, "y": 20, "unit_count": 5}]}]}
                self.assertEqual(tm.TERRAIN_ATTRITION_LEGEND in tm.render_briefing_maps(grid, view, key), marked, key)

    def test_offer_shown_to_the_player_is_not_yet_accepted(self):
        from ai_agent.faction_ai.run_turn import _collect_deal_outcomes
        order = {"type": "propose_deal", "target_faction_key": "rom_rome", "actions": ["non_aggression_pact"], "offer_gold": 500}
        for message, accepted in (("dispatched_to_human actions=non_aggression_pact", False), ("treaty confirmed", True)):
            out = _collect_deal_outcomes([{"status": "executed", "actions": [{"type": "propose_deal", "ok": True, "message": message,
                "return_value": {"accepted": True, "target_faction_key": "rom_rome"}}]}], [order])
            self.assertEqual((out[0]["accepted"], out[0]["dispatched_to_human"]), (accepted, not accepted))

    def test_army_left_in_double_time_by_the_native_ai_can_move(self):
        from ai_agent.faction_ai import briefing, movement
        raw = "MILITARY_FORCE_ACTIVE_STANCE_TYPE_DOUBLE_TIME"
        self.assertEqual((briefing.STANCE_LABELS[raw], movement.stance_name(raw)), ("MARCH", "MARCH"))

    def test_rest_of_a_dropped_route_is_sent_once(self):
        from ai_agent.faction_ai import run_turn as rt
        from ai_agent.faction_ai.telemetry import TurnTiming
        route = [(305, 402), (308, 402), (313, 411)]
        order = {"type": "move_army", "cqi": 5, "x": 305, "y": 402, "requested_xy": [313, 411],
                 "waypoints": route, "approach_region_key": "rom_italia_picenum"}
        army = {"cqi": 5, "x": 300, "y": 406, "stance": "DEFAULT", "movement_remaining_pct": 100}
        view = {"campaign_name": "main_rome", "our_faction": {"key": "rom_rome", "armies": [army], "at_war_with": []}}
        batch = rt.build_state_writer_batches([order], "rom_rome", mid_turn=True)
        ack = [{"status": "executed", "actions": [{"type": "move_to", "ok": True, "index": i + 1} for i in range(3)]}]
        def position(x, y, spent):
            return {5: {"cqi": 5, "x": x, "y": y, "movement_percent": spent, "in_settlement": False}}, "receipt"
        for first, expected in ((position(305, 402, 19), route[1:]), (position(305, 402, 90), None)):
            sent = []
            with tempfile.TemporaryDirectory() as tmp, \
                 mock.patch.object(rt, "read_move_positions", side_effect=[first, position(310, 408, 100)]), \
                 mock.patch.object(rt, "submit_batches", side_effect=lambda b, **_: sent.extend(b) or ack):
                outcomes, _ = rt._read_and_recover_moves(
                    faction_key="rom_rome", turn=3, step=1, briefing=view, orders=[order], batches=list(batch), acks=list(ack),
                    memory_path=Path(tmp) / "m.json", terrain_map=None, retries_used=set(), attempted_moves=set(),
                    timing=TurnTiming(), before_order_write=None, after_execute_fn=None, check_cancel=None)
            tiles = [(a["x"], a["y"]) for b in sent for a in b["actions"] if a["type"] == "move_to"]
            self.assertEqual(tiles, expected or [])
            self.assertEqual(outcomes[0]["to_xy"], (310, 408) if expected else (305, 402))

    def test_building_categories_know_rome2_names(self):
        from ai_agent.faction_ai.briefing import classify_building_category as category
        for key, expected in (("greek_religious_poseidon_2", "public_order"), ("east_tax_2", "economy"),
                              ("greek_town_centre_1", "civic_po_econ"), ("barb_commons_storage_2", "civic_po_econ")):
            self.assertEqual(category(key), expected, key)


class Rome2OrdersTests(unittest.TestCase):
    def test_mobile_army_with_unreported_stance_can_stage_without_terrain(self):
        from ai_agent.faction_ai import briefing, directed_movement, executor
        faction = {"key": "rom_test", "characters": [
            {"cqi": 9, "is_general": True, "region": "home", "x": 20, "y": 20, "in_settlement": True},
        ], "forces": [{"is_army": True, "general_cqi": 9, "force_cqi": 9, "units": [{"key": "inf"}]}]}
        armies = briefing._extract_mobile_armies(faction, {})
        self.assertTrue(armies[0]["can_move"])
        self.assertEqual(armies[0]["stance"], "UNKNOWN")
        view = {"campaign_name": "main_rome", "our_faction": {"key": "rom_test", "armies": armies,
                "regions": [{"key": "home", "x": 20, "y": 20}]}, "notable_factions": [
                    {"key": "rom_other", "nearby_regions": [{"key": "there", "x": 70, "y": 20}]}]}
        raw = [{"type": "stage_near_settlement", "cqi": 9, "target_region_key": "there"}]
        moves, rejected, goals = directed_movement.resolve_orders(raw, view, None, {}, resume=False)
        self.assertFalse(rejected)
        valid, rejected = executor.validate_orders(moves, view)
        self.assertFalse(rejected)
        self.assertLessEqual(valid[0]["x"], 30)
        self.assertIn(9, directed_movement.validated_goals(goals, valid))
        view["our_faction"]["key"] = "att_fact_test"
        self.assertFalse(directed_movement.resolve_orders(raw, view, None, {}, resume=False)[0])

    def test_rome_attack_approach_and_occupied_town(self):
        from ai_agent.faction_ai import executor
        army = dict(cqi=1, x=21, y=20, can_move=True, stance="DEFAULT", region_key="home")
        guard = dict(army, cqi=2, x=20, in_settlement=True)
        view = {"campaign_name": "main_rome", "our_faction": {"key": "rom_test",
                "at_war_with": ["rom_other"], "armies": [army, guard],
                "regions": [{"key": "home", "x": 20, "y": 20}]}, "notable_factions": [
                    {"key": "rom_other", "nearby_regions": [{"key": "there", "x": 70, "y": 20}]}]}
        attack = dict(type="attack_settlement", target_region_key="there", cqi=1)
        valid, rejected = executor.validate_orders([attack], view)
        self.assertFalse(rejected)
        self.assertEqual((valid[0]["type"], valid[0]["x"]), ("move_army", 31))
        join = dict(type="move_army", cqi=1, x=20, y=20, target_region_key="home")
        valid, rejected = executor.validate_orders([join], view)
        self.assertFalse(valid)
        self.assertIn("already inside home", rejected[0]["reason"])
        guard["in_settlement"] = False
        valid, rejected = executor.validate_orders([join], view)
        self.assertFalse(rejected)
        self.assertTrue(valid[0]["join_settlement"])

    def test_player_cannot_be_a_rival(self):
        from campaign_data.launcher.rome2 import rivals
        state = {"player_faction": "rom_a", "factions": [
            {"key": "rom_a", "is_human": True}, {"key": "rom_b", "is_human": False}]}
        self.assertEqual(rivals(state, ["rom_b"]), "rom_a")
        for keys in ([], ["rom_a"], ["rom_b", "rom_b"], ["rom_missing"]):
            with self.assertRaises(ValueError):
                rivals(state, keys)

    def test_rome_prompt_excludes_unsupported_packages(self):
        from ai_agent.faction_ai.planner import build_turn_system_prompt
        for debug in (False, True):
            prompt = build_turn_system_prompt("", rome2=True, native_construction=True, debug_reasons=debug)
            self.assertIn('"actions":["trade_agreement"]', prompt)
            self.assertIn('"type":"raise_army"', prompt)
            self.assertIn('"type":"transfer_units"', prompt)
            self.assertIn('"type":"break_treaty"', prompt)
        self.assertIn('"type":"transfer_units"', build_turn_system_prompt(""))

    def test_stock_campaign_profiles(self):
        from ai_agent.faction_ai import config
        from campaign_data.launcher import app, profiles
        raw = app._profile_template(app.DEFAULT_PROFILE)
        for prefix in ("rom_", "gaul_", "emp_", "dei_", "anymod_"):
            player, rival = prefix + "player", prefix + "rival"
            profile = profiles.resolve_profile(dict(raw, watched=[rival]))
            state = {"player_faction": player, "factions": [
                {"key": player, "is_human": True}, {"key": rival, "is_human": False}]}
            self.assertEqual(profiles.validate_roster(profile, state), player)
            with self.assertRaises(ValueError):
                profiles.validate_roster(profiles.resolve_profile(dict(raw, watched=[player])), state)

    def test_isolated_bridge_paths(self):
        import app_paths
        from bridge.install import runtime_config
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, {"ROME2_AI_DATA_DIR": folder}):
            self.assertEqual(app_paths.data_root(), Path(folder).resolve())
            self.assertIn(app_paths.state_reader_dir().as_posix(), runtime_config())
            self.assertIn(app_paths.state_writer_dir().as_posix(), runtime_config())

    def test_mod_packs_override_and_extend_stock_data(self):
        import struct
        from bridge import install, mods, recruitment
        from tools.rome2_pack import build_pack_bytes

        def table(keys, guid=True):
            head = b"\xfd\xfe\xfc\xff" + struct.pack("<H", 36) + ("0" * 36).encode("utf-16le") if guid else b""
            return head + b"\1" + struct.pack("<I", len(keys)) + b"".join(
                struct.pack("<H", len(k)) + k.encode() for k in keys)

        read = lambda data: [row[0] for row in recruitment._rows(data, 0, 1, 0)]
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, {"ROME2_AI_DATA_DIR": folder}):
            game, workshop = Path(folder) / "game", Path(folder) / "workshop"
            (game / "data").mkdir(parents=True)
            workshop.mkdir()
            t = "db/groupings_military_tables/"
            (game / "data" / mods.STOCK_SOURCE_PACK).write_bytes(build_pack_bytes({
                t + "stock": table(["a"]), t + "shared": table(["old"]), "lua_scripts/x.lua": b"stock"}))
            first, second = workshop / "first.pack", workshop / "second.pack"
            first.write_bytes(build_pack_bytes({t + "_new": table(["any key"], guid=False), t + "broken": b"\1\2",
                                                "lua_scripts/x.lua": b"first"}))
            second.write_bytes(build_pack_bytes({t + "shared": table(["new"]), "lua_scripts/x.lua": b"second"}))
            self.assertEqual(mods.PackSet(game).table("groupings_military", read), ["old", "a"])
            chosen = mods.resolve([str(first), str(second)])
            mods.select(chosen)
            packs = mods.PackSet(game)
            self.assertEqual(packs.table("groupings_military", read), ["any key", "new", "a"])
            self.assertEqual(packs.unreadable, {t + "broken"})
            self.assertEqual(packs.read("lua_scripts/x.lua"), b"first")
            text = install.mod_list_text(game)
            self.assertEqual(text.count("add_working_directory"), 1)
            self.assertLess(text.index(install.PACK_NAME), text.index("first.pack"))
            self.assertIn("native_recruitment_only = true", install.runtime_config())
            mods.select([])
            self.assertIn("native_recruitment_only = false", install.runtime_config())
            with self.assertRaises(ValueError):
                mods.resolve([str(workshop / "missing.pack")])
        from campaign_data.launcher import profiles
        for value in (["C:/a.pack", "C:/b.pack"], "C:/a.pack;C:/b.pack"):
            self.assertEqual(profiles._mods(value), ("C:/a.pack", "C:/b.pack"))
        self.assertEqual(profiles._mods("launcher"), "launcher")
        with self.assertRaises(ValueError):
            profiles._mods("other")

    def test_launcher_mod_selection_is_read_only_and_ordered(self):
        from bridge import mods
        rows = [dict(game="rome2", active=True, order=2, packfile="C:/b.pack"),
                dict(game="rome2", active=True, order=1, packfile="C:/a.pack"),
                dict(game="rome2", active=False, order=0, packfile="C:/off.pack"),
                dict(game="attila", active=True, order=0, packfile="C:/other.pack")]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "20190104-moddata.dat"
            path.write_text(json.dumps(rows), encoding="utf-8")
            before = path.read_bytes()
            self.assertEqual([p.name for p in mods.launcher_packs(Path(folder))], ["a.pack", "b.pack"])
            self.assertEqual(path.read_bytes(), before)

    def test_script_only_recruitment_charges(self):
        import struct
        from bridge import recruitment
        units = {"a": (210, 44, 1), "b": (210, 55, 1), "c": (320, 67, 1)}
        with mock.patch.object(recruitment, "active_land_units", return_value=units):
            files = recruitment.recruitment_incidents(None)
            self.assertEqual(files, recruitment.recruitment_incidents(None))
        incidents, charges = files.values()
        self.assertEqual(struct.unpack_from("<I", incidents, 87)[0], 2)
        self.assertEqual(struct.unpack_from("<I", charges, 87)[0], 2)
        for price in (210, 320):
            key = f"llm_rome2_recruit_{price}".encode()
            self.assertIn(b"\0" + struct.pack("<H", len(key)) + key, incidents)
            self.assertEqual(charges.count(key), 1)
            self.assertIn(f"AMOUNT[-{price}]".encode(), charges)

    def test_stock_roster_when_installed(self):
        from bridge.recruitment import recruitment_lua
        from bridge.install import STOCK_SOURCE_PACK
        from bridge.mods import PackSet
        root = rome2_paths.detect_game_root()
        if not root or not (root / "data" / STOCK_SOURCE_PACK).exists():
            self.skipTest("ROME II data pack unavailable")
        lua = recruitment_lua(PackSet(root, []))
        self.assertIn('["rom_aedui"]="gallic"', lua)
        self.assertIn('["Cel_Slingers"]={recruitment_cost=280,', lua)
        self.assertIn('["Cel_Youths"]={recruitment_cost=320,', lua)
        self.assertIn('[0]=2,', lua)
        for name in ("rome", "gaul", "punic", "greek", "3c", "emperor", "invasion"):
            self.assertIn(f'["main_{name}"]={{', lua)
        for prefix in ("gaul", "pun", "pel", "3c", "emp", "inv"):
            self.assertRegex(lua, rf'\["{prefix}_\w+"\]="\w+"')

class Rome2PathfindingTests(unittest.TestCase):
    def test_static_classes_and_truncated_tiles(self):
        import struct
        from ai_agent.faction_ai.terrain_map import parse_rome2_pathfinding

        data = (b"\x89PPD\r\n\x1a\n" + struct.pack("<III", 1, 1, 3) + b"abc" +
                struct.pack("<HH", 2, 2) +
                b"".join(struct.pack("<6xH", value << 12) for value in (0, 1, 2, 6)))
        grid = parse_rome2_pathfinding(data)
        self.assertTrue(grid.is_land_passable(0, 0))
        self.assertTrue(grid.is_open_sea(1, 0))
        self.assertEqual(grid.classify(0, 1), "#")
        self.assertFalse(grid.is_land_passable(1, 1))
        self.assertFalse(grid.is_open_sea(1, 1))
        for bad in (b"", data[:-1], data[:12], b"bad" + data[3:]):
            with self.assertRaises(ValueError):
                parse_rome2_pathfinding(bad)


class MovieWaitTests(unittest.TestCase):
    def test_waits_last_through_a_movie(self):
        """Scripts stop during a movie. The game runs and its heartbeat is old."""
        import time
        from bridge import client
        from game_controler.start_game_continue import launch_continue
        from state_writer import write
        with tempfile.TemporaryDirectory() as tmp:
            beat = Path(tmp) / "heartbeat.txt"
            beat.write_text("x", encoding="utf-8")
            now = time.monotonic()
            with mock.patch.object(client, "ipc_dir", return_value=Path(tmp)), \
                 mock.patch.object(launch_continue, "is_rome2_running", return_value=True) as running:
                self.assertIsNone(client.keep_waiting(now - 1, now - 20))
                os.utime(beat, (time.time() - 30,) * 2)
                self.assertGreater(client.keep_waiting(now - 1, now - 20), now)
                self.assertIsNone(client.keep_waiting(now - 1, now - client.MOVIE_LIMIT_S - 1))
                result = Path(tmp) / "result.json"

                def movie_ends(_seconds):
                    result.write_text('{"command_id": "a", "status": "executed"}', encoding="utf-8")

                with mock.patch.object(write.time, "sleep", movie_ends):
                    self.assertEqual(write.wait_for_result("a", result, timeout_s=0)["status"], "executed")
                running.return_value = False
                self.assertIsNone(client.keep_waiting(now - 1, now - 20))
