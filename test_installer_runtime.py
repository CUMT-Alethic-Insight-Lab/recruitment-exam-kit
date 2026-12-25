"""Synthetic diagnostics. No installers, account changes or external services."""
import os
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import make_launcher_bat as launcher
from installer import installer_app as app


class InstallerRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.spec = app.load_spec()
        self.root = Path.cwd() / "synthetic paths"
        self.logger = Mock()
        self.engine = app.Engine(self.spec, None, self.root, "kimi", self.logger)
        self.engine._verify_payload_file = Mock(return_value=self.root / "setup.exe")
        self.engine._wait_for_file = Mock(return_value=True)
        self.enterContext(patch.dict(os.environ, LOCALAPPDATA=str(self.root)))
        self.enterContext(patch.object(os, "get_exec_path", return_value=[
            str(self.root / "old"), str(self.root / "new")]))
        self.file = self.enterContext(patch.object(os.path, "isfile", return_value=True))
        self.run = self.enterContext(patch.object(app, "run_argv"))

    def test_python_broken_target_then_old_path_then_good_path(self):
        self.run.side_effect = [(-1, "broken"), (0, "3.11.1 old"), (0, "3.14.0 new")]
        ok, detail = app.probe_component("python", self.spec)
        self.assertTrue(ok)
        self.assertIn(str(self.root / "new" / "python.exe"), detail)
        self.assertEqual(self.run.call_count, 3)

    def test_bad_git_ignored(self):
        for result in [(1, "git version 2.55.0"), (0, ""), (0, "git version 1.9.1")]:
            self.run.return_value = result
            self.assertFalse(app.probe_component("git", self.spec)[0])

    def test_launcher_fallback(self):
        self.file.side_effect = lambda p: Path(p).name == "py.exe"
        self.run.return_value = (0, "3.12.10 exe")
        self.assertTrue(app.probe_component("python", self.spec)[0])
        self.assertEqual(self.run.call_args.args[0][1], "-3.12")

    def install(self, key, rc):
        self.file.return_value = False
        def finish(*args, **kwargs):
            self.file.return_value = True
            return Mock(returncode=rc)
        self.process = self.enterContext(patch.object(app.subprocess, "run", side_effect=finish))
        self.enterContext(patch.object(Path, "mkdir"))
        self.engine.step_component(key)

    def test_git_sfx_one_argument_and_version(self):
        self.run.return_value = (0, "git version 2.55.0.windows.5")
        self.install("git", 0)
        target = os.path.expandvars(self.spec["components"]["git"]["target_dir"])
        self.assertEqual(self.process.call_args.args[0][1:], ["-y", "-o" + target])
        self.assertEqual(self.run.call_args.args[0], [str(Path(target) / "cmd/git.exe"), "--version"])
        self.assertIn("found=True", str(self.logger.tech.call_args_list))

    def test_sfx_success_without_file(self):
        self.engine._wait_for_file.return_value = False
        with self.assertRaises(app.InstallError):
            self.install("git", 0)
        self.assertEqual(self.engine._wait_for_file.call_args.kwargs["seconds"], 120)
        self.assertIn("found=False", str(self.logger.tech.call_args_list))
        self.run.assert_not_called()

    def test_sfx_failure_before_wait(self):
        with self.assertRaises(app.InstallError):
            self.install("git", 2)
        self.assertIn("exit_code=2", str(self.logger.tech.call_args_list))
        self.engine._wait_for_file.assert_not_called()

    def test_new_install_broken_target_cannot_hide_behind_path(self):
        self.run.side_effect = [(1, "broken"), (0, "git version 2.55.0")]
        with self.assertRaises(app.InstallError):
            self.install("git", 0)
        self.assertEqual(self.run.call_count, 1)

    def test_python_log_and_exit_code(self):
        with self.assertRaises(app.InstallError):
            self.install("python", 3)
        argv = self.process.call_args.args[0]
        self.assertEqual(argv[-2], "/log")
        self.assertEqual(Path(argv[-1]).parent, self.root)
        for field in ("LOCALAPPDATA=", "TEMP=", "exit_code=3", "process_bits="):
            self.assertIn(field, str(self.logger.tech.call_args_list))

    def test_moved_workdir_stops_before_replacement(self):
        cfg = {"agent_workdir": str(self.root / "old" / app.WORKDIR_NAME)}
        with patch.object(app, "read_installed_config", return_value=cfg), patch.object(Path, "mkdir") as mkdir:
            with self.assertRaises(app.InstallError):
                self.engine.step_extract_kit()
            mkdir.assert_not_called()

    def test_checked_in_launchers_match_generator(self):
        for name, body in [("启动考试系统", launcher.BAT), ("启动机试服务", launcher.WRAPPER),
                           ("启动会话接收服务", launcher.RECEIVER)]:
            self.assertEqual(Path(__file__).with_name(name + ".bat").read_text("gbk"), body)
            self.assertIn(self.spec["components"]["python"]["probe_args"][-1], body)
        self.assertIn(self.spec["components"]["git"]["version_regex"], launcher.BAT)
