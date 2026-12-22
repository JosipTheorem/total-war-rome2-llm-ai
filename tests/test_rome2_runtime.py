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
