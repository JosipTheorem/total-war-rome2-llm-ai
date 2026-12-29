"""Offline tests for campaign_data/live_test/run_live_test.py (nothing is launched)."""

from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("run_live_test", REPO_ROOT / "campaign_data" / "live_test" / "run_live_test.py")
rlt = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
sys.modules["run_live_test"] = rlt  # dataclasses need the module registered before it runs
_spec.loader.exec_module(rlt)


class LiveTestRunnerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.steam = self.enterContext(mock.patch.object(rlt.lc_mod, "is_process_running", return_value=True))
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.save_dir = root / "saves"
        self.game_root = root / "game"
        self.save_dir.mkdir()
        self.game_root.mkdir()
        (self.game_root / "Rome2.exe").write_bytes(b"")
        (self.save_dir / "Arverni_test.save").write_bytes(b"save")

    def plan(self, *argv: str):
        return rlt.build_plan(rlt.parse_args(list(argv)), save_dir=self.save_dir, game_root=self.game_root)

    def test_missing_steam_stops_before_writing_or_launching(self):
        plan = self.plan("--world", "grand")
        plan.run_dir = self.game_root / "output"
        self.steam.return_value = False
        with mock.patch.object(rlt, "build_plan", return_value=plan), mock.patch.object(rlt.launch_rome2, "launch_campaign") as start:
            self.assertEqual(rlt.main(["--world", "grand", "--dry-run"]), 2)
            self.assertEqual(rlt.main(["--world", "grand", "--fresh"]), 2)
        start.assert_not_called()
        self.assertFalse(plan.run_dir.exists())

    def test_unsafe_label_refused(self):
        self.assertTrue(self.plan("--world", "grand", "--label", "../outside").problems)

    def test_summary_reads_nested_actions_and_ignores_pending_batches(self):
        actions = [{"type": "recruit_unit", "ok": True, "message": "queued"},
                   {"type": "construct_building", "ok": False, "message": "blocked"}]
        self.assertEqual(rlt._action_summary([{"actions": actions}, {"status": "queued"}]), actions)

    def test_failed_launch_still_closes_our_game_and_restores_saves(self):
        plan = self.plan("--world", "grand", "--fresh")
        plan.run_dir = Path(self.tmp.name) / "run"
        root = Path(self.tmp.name) / "backups"

        def launch(*_args, **_kwargs):
            (root / "new").mkdir(parents=True)
            (root / "new" / "manifest.json").write_text("{}", encoding="utf-8")
            note = self.game_root / rlt.launch_rome2.IPC_DIR_NAME / rlt.launch_rome2.LAST_LAUNCH_FILE
            note.parent.mkdir(parents=True)
            note.write_text(json.dumps({"time": time.time() + 1, "pid": 4321}), encoding="utf-8")
            raise KeyboardInterrupt

        with mock.patch.object(rlt.rome2_paths, "is_rome2_running", return_value=False), \
             mock.patch.object(rlt.sw_write, "DEFAULT_COMMAND_PATH", self.game_root / "command.json"), \
             mock.patch.object(rlt.sw_write, "enable_serialized_writes"), \
             mock.patch.object(rlt.launch_rome2, "BACKUP_ROOT", root), \
             mock.patch.object(rlt.launch_rome2, "launch_campaign", side_effect=launch), \
             mock.patch.object(rlt.launch_rome2, "restore_user_data", return_value=[]) as restore, \
             mock.patch.object(rlt, "_close_game") as close, self.assertRaises(KeyboardInterrupt):
            rlt.run(plan)
        close.assert_called_once_with(4321)
        restore.assert_called_once_with(root / "new")

    def test_preset_resolves_without_problems(self) -> None:
        plan = self.plan("--world", "grand", "--fresh")
        self.assertEqual(plan.problems, [])
        self.assertEqual(plan.player_faction, "rom_arverni")
        self.assertEqual(len(plan.factions), 4)
        self.assertEqual(plan.ai.agent, rlt.config.AGENT)

    def test_overrides_and_app_default_model(self) -> None:
        plan = self.plan("--world", "grand", "--factions", "rom_a, rom_b", "--agent", "claude",
                         "--thinking", "low", "--max-steps", "1", "--label", "mine")
        self.assertEqual(plan.factions, ("rom_a", "rom_b"))
        self.assertEqual((plan.ai.agent, plan.ai.model, plan.ai.thinking), ("claude", None, "low"))
        self.assertEqual(plan.max_steps, 1)
        self.assertEqual(plan.run_dir.name, "mine")

    def test_native_baseline_and_comparison_options(self) -> None:
        plan = self.plan("--world", "grand", "--native", "--factions", "rom_rome",
                         "--agent", "ollama", "--export-final-save", "COMPARE_WRE_NATIVE.save")
        self.assertEqual(plan.problems, [])  # no LLM checks in native mode (ollama without model is fine)
        self.assertTrue(plan.native)
        self.assertTrue(plan.directed_movement)  # on by default, like the app
        self.assertEqual(plan.export_final_save, "COMPARE_WRE_NATIVE.save")
        llm = self.plan("--world", "grand", "--imperial-mode", "hybrid", "--no-directed-movement")
        self.assertEqual((llm.imperial_mode, llm.directed_movement), ("hybrid", False))
        bad = self.plan("--world", "grand", "--export-final-save", "..\\x.txt")
        self.assertTrue(any("--export-final-save" in p for p in bad.problems))

    def test_export_never_overwrites_an_existing_save(self) -> None:
        plan = self.plan("--world", "grand", "--export-final-save", "Arverni_test.save")
        ckpts = Path(self.tmp.name) / "ckpt"
        ckpts.mkdir()
        (ckpts / "turn_050.save").write_bytes(b"final")
        out = Path(rlt._export_final_save(plan, ckpts, self.save_dir))
        self.assertEqual((self.save_dir / "Arverni_test.save").read_bytes(), b"save")  # untouched
        self.assertEqual(out.read_bytes(), b"final")
        self.assertNotEqual(out.name, "Arverni_test.save")

    def test_problems_are_reported(self) -> None:
        plan = self.plan("--world", "grand", "--base-save", "missing.save", "--agent", "ollama",
                         "--factions", "rom_arverni")
        joined = " | ".join(plan.problems)
        for expected in ("Base save not found", "needs --model", "cannot also be an LLM faction"):
            self.assertIn(expected, joined)

    def test_fresh_and_restore_latest_are_exclusive(self) -> None:
        with self.assertRaises(SystemExit):
            rlt.parse_args(["--world", "grand", "--fresh", "--restore-latest"])

    def test_dry_run_launches_nothing(self) -> None:
        ready = self.plan("--world", "grand")
        with mock.patch.object(rlt, "build_plan", return_value=ready), \
             mock.patch.object(rlt, "run") as run, mock.patch.object(rlt.launch_rome2, "launch_campaign") as popen:
            self.assertEqual(rlt.main(["--world", "grand", "--dry-run"]), 0)
        run.assert_not_called()
        popen.assert_not_called()

    def test_refuses_when_the_game_is_already_running(self) -> None:
        plan = self.plan("--world", "grand")
        plan.run_dir = Path(self.tmp.name) / "run"
        with mock.patch.object(rlt.rome2_paths, "is_rome2_running", return_value=True), \
             mock.patch.object(rlt, "_close_game") as close, mock.patch.object(rlt.launch_rome2, "launch_campaign") as launch:
            self.assertEqual(rlt.run(plan), 2)
        close.assert_not_called()
        launch.assert_not_called()
        self.assertFalse(plan.run_dir.exists())  # nothing touched


if __name__ == "__main__":
    unittest.main()
