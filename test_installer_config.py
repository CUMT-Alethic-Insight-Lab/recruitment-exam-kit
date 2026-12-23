import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from installer import installer_app as installer


class TestInstallerConfig(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.payload = root / "payload"
        self.payload.mkdir()
        self.target = root / "install"
        self.defaults = {
            "cloud_base": "https://default.invalid/recruitment",
            "campaign_id": "new",
            "upload_mode": "cloud",
            "lan_receiver_base": "",
            "agent": "kimi",
            "agent_workdir": "",
        }
        for name in installer.REQUIRED_KIT_FILES:
            (self.payload / name).write_text("new program", encoding="utf-8")
        self.write_config(self.payload, self.defaults)

    @staticmethod
    def write_config(directory, cfg):
        directory.mkdir(exist_ok=True)
        (directory / "config.json").write_text(json.dumps(cfg), encoding="utf-8")

    def engine(self, agent="opencode"):
        return installer.Engine({}, installer.Payload(self.payload, self.payload),
                                self.target, agent, installer.Logger(echo=False),
                                stage_only=True)

    def test_fresh_install_uses_selected_agent_and_default_workdir(self):
        engine = self.engine()
        engine.run_step(0)
        engine.run_step(1)
        cfg = installer.read_installed_config(self.target)
        self.assertEqual(cfg, {**self.defaults, "agent": "opencode",
                               "agent_workdir": str(self.target / installer.WORKDIR_NAME)})

    def test_repair_preserves_old_settings_and_exam_data(self):
        old = {
            "cloud_base": "https://exam.invalid/recruitment",
            "campaign_id": "old",
            "upload_mode": "lan",
            "lan_receiver_base": "http://127.0.0.1:9999",
            "agent": "opencode",
            "agent_workdir": str(self.target / "Custom Workdir"),
            "exam_port": 9900,
            "extra_setting": {"nested": True},
        }
        self.write_config(self.target, old)
        config = self.target / "config.json"
        original = config.read_bytes()
        state = self.target / "state.json"
        state.write_text('{"stage":"finished"}', encoding="utf-8")
        pending = self.target / "pending_upload"
        pending.mkdir()
        meta = pending / "test.meta.json"
        meta.write_text('{"uploaded":false}', encoding="utf-8")

        engine = self.engine(agent="kimi")
        engine.run_step(0)
        self.assertEqual(config.read_bytes(), original)
        engine.run_step(1)

        self.assertEqual(installer.read_installed_config(self.target), {**old, "agent": "kimi"})
        self.assertEqual(state.read_text(encoding="utf-8"), '{"stage":"finished"}')
        self.assertEqual(meta.read_text(encoding="utf-8"), '{"uploaded":false}')
        self.assertEqual((self.target / "exam_server.py").read_text(encoding="utf-8"), "new program")

    def test_invalid_installed_config_stops_before_copying_program(self):
        self.target.mkdir()
        path = self.target / "config.json"
        program = self.target / "exam_server.py"
        program.write_text("old program", encoding="utf-8")
        for config in (
            "{bad",
            "[]",
            "{}",
            json.dumps({**self.defaults, "cloud_base": "http://[invalid"}),
            json.dumps({**self.defaults, "upload_mode": "LAN"}),
            json.dumps({**self.defaults, "upload_mode": "lan"}),
        ):
            with self.subTest(config=config):
                path.write_text(config, encoding="utf-8")
                with self.assertRaises(installer.InstallError):
                    self.engine().run_step(0)
                self.assertEqual(path.read_text(encoding="utf-8"), config)
                self.assertEqual(program.read_text(encoding="utf-8"), "old program")

    def test_missing_old_config_does_not_fall_back_to_payload_defaults(self):
        self.target.mkdir()
        (self.target / "state.json").write_text('{"stage":"finished"}', encoding="utf-8")
        with self.assertRaises(installer.InstallError):
            self.engine().run_step(0)
        self.assertFalse((self.target / "config.json").exists())
        self.assertFalse((self.target / "exam_server.py").exists())

    def test_failed_config_replacement_leaves_old_file_for_retry(self):
        self.write_config(self.target, self.defaults)
        path = self.target / "config.json"
        original = path.read_bytes()
        engine = self.engine()
        engine.run_step(0)
        with patch.object(Path, "replace", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                engine.run_step(1)
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(list(self.target.glob(".config-*.tmp")), [])
        engine.run_step(1)
        self.assertEqual(installer.read_installed_config(self.target)["agent"], "opencode")
