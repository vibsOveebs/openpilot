"""Regression tests for fresh devices with the private route directory."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

from openpilot.sunnypilot.mapd import mapd_manager as manager


class EndOfTick(Exception):
  pass


class TestMapStartup(TestCase):
  def setUp(self):
    base = Path(self.enterContext(TemporaryDirectory()))
    self.routes = base / "es3x-private/routes"
    self.routes.mkdir(parents=True)
    self.root = base / "media/0/osm"
    self.enterContext(mock.patch.object(manager.Paths, "mapd_root", return_value=str(self.root)))
    for name in ("config_realtime_process", "update_installed_version", "set_offroad_alert", "update_osm_db"):
      self.enterContext(mock.patch.object(manager, name))
    params = self.enterContext(mock.patch.object(manager, "params"))
    params.get.return_value = None
    params.get_bool.return_value = False
    self.data = self.enterContext(mock.patch.object(manager, "OsmMapData")).return_value
    clock = self.enterContext(mock.patch.object(manager, "Ratekeeper"))
    clock.return_value.keep_time.side_effect = EndOfTick

  def test_clean_install_and_restart(self):
    self.assertFalse(self.root.parent.exists())
    with self.assertRaises(EndOfTick):
      manager.main_thread()
    self.assertTrue(self.root.is_dir())
    self.data.tick.assert_called_once()
    sentinel = self.root / "existing-map"
    sentinel.write_bytes(b"keep")
    with self.assertRaises(EndOfTick):
      manager.main_thread()
    self.assertEqual(self.data.tick.call_count, 2)
    self.assertEqual(sentinel.read_bytes(), b"keep")
    self.assertFalse((self.root.parent / "realdata").exists())
    self.assertEqual(list(self.routes.iterdir()), [])

  def test_unusable_path_does_not_report_success(self):
    self.root.parent.mkdir(parents=True)
    self.root.write_bytes(b"file")
    with self.assertRaises(FileExistsError):
      manager.main_thread()
    self.data.tick.assert_not_called()
    self.assertEqual(self.root.read_bytes(), b"file")
