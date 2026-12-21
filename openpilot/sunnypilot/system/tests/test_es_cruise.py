"""Cruise settings file for the ES 3X branch. Uses a temporary folder; no device settings are touched."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from openpilot.sunnypilot.system import es_cruise


class TestEsCruiseSettings(unittest.TestCase):
  def setUp(self):
    self.dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
    patcher = mock.patch.object(es_cruise, 'settings_path', lambda: self.dir / 'settings' / 'cruise.json')
    patcher.start()
    self.addCleanup(patcher.stop)

  def test_on_by_default_and_round_trip(self):
    self.assertTrue(es_cruise.set_speed_priority_enabled())   # no file yet
    es_cruise.set_set_speed_priority(False)
    self.assertFalse(es_cruise.set_speed_priority_enabled())
    es_cruise.set_set_speed_priority(True)
    self.assertTrue(es_cruise.set_speed_priority_enabled())
    self.assertEqual(json.loads(es_cruise.settings_path().read_text()), {es_cruise.SET_SPEED_PRIORITY: True})
    self.assertEqual([p.name for p in es_cruise.settings_path().parent.iterdir()], ['cruise.json'])   # no temporary file left

  def test_damaged_file_falls_back_to_the_default(self):
    path = es_cruise.settings_path()
    path.parent.mkdir(parents=True)
    for text in ('{not json', '[1, 2]', '{"SetSpeedPriority": "yes"}', '{"SetSpeedPriority": 1}'):
      with self.subTest(text):
        path.write_text(text)
        self.assertTrue(es_cruise.set_speed_priority_enabled())

  def test_unknown_entries_are_dropped_on_write(self):
    path = es_cruise.settings_path()
    path.parent.mkdir(parents=True)
    path.write_text('{"SetSpeedPriority": false, "Other": 1}')
    self.assertFalse(es_cruise.set_speed_priority_enabled())
    es_cruise.set_set_speed_priority(False)
    self.assertEqual(json.loads(path.read_text()), {es_cruise.SET_SPEED_PRIORITY: False})


if __name__ == '__main__':
  unittest.main()
