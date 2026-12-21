"""Sanity checks on the traces. No connection to vehicle services."""
import json
import tempfile
import unittest
from pathlib import Path

from build import checks, load, HERE


class TestReplay(unittest.TestCase):
  @classmethod
  def setUpClass(cls):
    cls.base = load(HERE / 'fixtures/review.txt')
    cls.paired = load(HERE / 'fixtures/paired.txt')
    cls.legacy = load(HERE / 'fixtures/legacy.txt')

  def test_legacy_failures_reproduced(self):
    original = checks(self.legacy, self.base)
    self.assertFalse(original['slows_when_interrupted'])
    self.assertFalse(original['honors_slowdown_without_lead'])
    self.assertFalse(original['matches_base_during_bend'])

  def test_new_replay(self):
    for label, ok in checks(self.paired, self.base).items():
      with self.subTest(label=label):
        self.assertTrue(ok)

  def test_clearance_changes_result(self):
    # The two recordings present the same radar/road observations. Only the
    # synthetic clearance grant after t=6 differs.
    a, b = self.paired['traffic'], self.paired['unknown']
    self.assertEqual(a[:121], b[:121])
    self.assertGreater(a[-1] - b[-1], 4.)
    self.assertEqual(self.base['traffic'], self.base['unknown'])

  def test_invalid_data_rejected(self):
    with tempfile.TemporaryDirectory() as tmp:
      path = Path(tmp) / 'in.txt'
      valid = (HERE / 'fixtures/paired.txt').read_text().splitlines()
      record = json.loads(valid[0][6:])
      record['mph'][1] = float('nan')
      for rows in [valid[1:], valid + valid[:1], ['TRACE ' + json.dumps(record)] + valid[1:]]:
        path.write_text('\n'.join(rows))
        with self.assertRaises(ValueError):
          load(path)

  def test_replay_only(self):
    html = (HERE / 'replay.html').read_text()
    self.assertIn("connect-src 'none'", html)
    self.assertIn('role="switch" aria-checked="true"', html)
    self.assertIn('<span id="flag">On</span>', html)
    for api in ('fetch(', 'WebSocket(', 'navigator.usb', 'navigator.serial', 'localStorage'):
      self.assertNotIn(api, html)


if __name__ == '__main__':
  unittest.main()
