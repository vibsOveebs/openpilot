"""Offline only. A temporary tree stands in for each drive."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, mock

from openpilot.common.params import Params
from openpilot.selfdrive.ui.sunnypilot.layouts.settings.es_resources import resource_status
from openpilot.sunnypilot.system.es3x_defaults import apply_display_defaults, DISPLAY_DEFAULTS
from openpilot.sunnypilot.selfdrive.controls.lib.e2e_alerts_helper import E2EAlertsHelper
from openpilot.system.loggerd import deleter, xattr_cache


class TestReplay(TestCase):
  def test_requires_fresh_parked_status_and_capacity(self):
    from openpilot.selfdrive.ui.sunnypilot.layouts.settings.es_replay import replay_allowed
    ds = SimpleNamespace(started=False, thermalStatus="ok", memoryUsagePercent=60)
    panda = SimpleNamespace(ignitionLine=False, ignitionCan=False, pandaType="tres")
    sm = mock.MagicMock()
    sm.all_checks.return_value = True
    sm.__getitem__.side_effect = {"deviceState": ds, "pandaStates": [panda]}.__getitem__
    state = SimpleNamespace(sm=sm, ignition=False, is_offroad=lambda: True)
    self.assertTrue(replay_allowed(state))
    for obj, key, value in ((state, "ignition", True), (ds, "started", True), (ds, "thermalStatus", "critical"),
                            (panda, "ignitionCan", True), (panda, "ignitionLine", True), (panda, "pandaType", "unknown"),
                            (ds, "memoryUsagePercent", 85)):
      with mock.patch.object(obj, key, value):
        self.assertFalse(replay_allowed(state))
    sm.all_checks.return_value = False
    self.assertFalse(replay_allowed(state))

  def test_preview_ignores_locked_empty_and_linked(self):
    from openpilot.selfdrive.ui.sunnypilot.layouts.settings.es_replay import latest_clip
    with TemporaryDirectory() as root:
      for n in (2, 10, 11, 12, 13):
        path = Path(root) / f"00000000--0123456789--{n}"
        path.mkdir()
        clip = path / "qcamera.ts"
        if n == 13:
          clip.symlink_to(expected)
        else:
          clip.write_bytes(b"road" if n != 12 else b"")
        if n == 10:
          expected = clip
        if n == 11:
          (path / "rlog.lock").touch()
      self.assertEqual(latest_clip(root), expected)

  def test_playback_reuses_texture_and_closes(self):
    import io
    from openpilot.selfdrive.ui.sunnypilot.layouts.settings import es_replay as replay
    player = replay.RoadReplay()
    player.start = 1.0
    proc = mock.Mock()
    proc.stdout = io.BytesIO(bytes(replay.FRAME_BYTES * 3))
    proc.poll.return_value = None
    player.process = proc
    with mock.patch.object(replay.rl, "load_texture_from_image", return_value=object()) as load, \
         mock.patch.object(replay.rl, "unload_texture") as unload, mock.patch.object(replay.rl, "update_texture") as update:
      for i in range(4):
        player.pump(2.0 + i * 0.1)
      player.stop()
      self.assertEqual(update.call_count, 3)
      self.assertEqual(len(player.frame), 0)
      self.assertTrue(proc.stdout.closed)
      load.assert_called_once()
      unload.assert_called_once()
      proc.kill.assert_called_once()
      proc.wait.assert_called_once()


class TestFirstRun(TestCase):
  def test_real_parameters(self):
    with TemporaryDirectory() as root:
      params = Params(root)
      params.put_bool("RecordFront", False, block=True)
      params.put("MadsSteeringMode", 2, block=True)
      apply_display_defaults(params)
      for key, value in DISPLAY_DEFAULTS.items():
        self.assertEqual(params.get(key), value)
      params.put_bool("BlindSpot", False, block=True)
      params.put("SpeedLimitMode", 0, block=True)
      apply_display_defaults(params)
      self.assertFalse(params.get_bool("BlindSpot"))
      self.assertEqual(params.get("SpeedLimitMode"), 0)
      self.assertEqual(params.get("MadsSteeringMode"), 2)
      self.assertFalse(params.get_bool("RecordFront"))
      self.assertIsNone(params.get("ToyotaEnhancedBsm"))
      self.assertIsNone(params.get("AutoLaneChangeTimer"))

  def test_resource_label(self):
    sm = mock.MagicMock()
    sm.__getitem__.return_value = SimpleNamespace(freeSpacePercent=11.56, memoryUsagePercent=64)
    sm.all_checks.return_value = True
    self.assertEqual(resource_status(sm), "11.6% free  ·  64% RAM used")
    sm.__getitem__.return_value.freeSpacePercent = float("nan")
    self.assertEqual(resource_status(sm), "Unavailable")
    sm.all_checks.return_value = False
    self.assertIn("Waiting", resource_status(sm))

  def test_cache_bound_and_live_marker(self):
    value = b"1"
    with mock.patch.object(xattr_cache, "_cached_attributes", xattr_cache.OrderedDict()) as cache, \
         mock.patch.object(xattr_cache, "_getxattr", lambda *_: value):
      for i in range(25000):
        xattr_cache.getxattr(str(i), "user.upload")
      self.assertEqual(len(cache), xattr_cache.MAX_ATTRIBUTES)
      self.assertNotIn(("0", "user.upload"), cache)
      value = b"0"
      self.assertEqual(xattr_cache.getxattr("24999", "user.upload", cache=False), b"0")
      value = b"x" * 1000
      xattr_cache.getxattr("oversize", "user.upload")
      self.assertNotIn(("oversize", "user.upload"), cache)

  def test_lead_departure_only_once_while_stopped(self):
    with TemporaryDirectory() as root:
      params = Params(root)
      apply_display_defaults(params)
      with mock.patch("openpilot.sunnypilot.selfdrive.controls.lib.e2e_alerts_helper.Params", return_value=params):
        helper = E2EAlertsHelper()
      lead = SimpleNamespace(present=True, dRel=4.0)
      car = SimpleNamespace(vEgo=3.0, standstill=False, gasPressed=False)
      streams = dict(carState=car, radarState=SimpleNamespace(leadOne=lead), carControl=SimpleNamespace(enabled=False),
                     modelV2=SimpleNamespace(position=SimpleNamespace(x=[40.])))
      events = mock.Mock()
      for _ in range(12):
        helper.update(streams, events)
      car.vEgo, car.standstill = 0.0, True
      for _ in range(80):
        helper.update(streams, events)
      events.add.assert_not_called()
      lead.dRel = 6.0
      for _ in range(50):
        helper.update(streams, events)
      events.add.assert_called_once()


class TestRecycling(TestCase):
  def setUp(self):
    self.root = Path(self.enterContext(TemporaryDirectory()))
    self.ext = Path(self.enterContext(TemporaryDirectory()))
    self.enterContext(mock.patch.object(deleter.Paths, "log_root", return_value=str(self.root)))
    self.enterContext(mock.patch.object(deleter.Paths, "log_root_external", return_value=str(self.ext)))
    self.mount = self.enterContext(mock.patch.object(Path, "is_mount", return_value=False))
    self.free = self.enterContext(mock.patch.object(deleter, "get_available_bytes", return_value=deleter.MIN_BYTES))
    self.percent = self.enterContext(mock.patch.object(deleter, "get_available_percent", return_value=9.9))

  def segment(self, n, root=None, locked=False):
    path = (root or self.root) / f"000000a1--a123456789--{n}"
    path.mkdir()
    (path / "ecamera.hevc").write_bytes(b"sample")
    if locked:
      (path / "rlog.lock").touch()
    return path

  def test_reserve_by_bytes_or_percent(self):
    files = [self.segment(n) for n in (10, 2)]
    self.percent.return_value = 10.0
    self.assertEqual(deleter.deleter_step(), (False, None))
    self.free.return_value -= 1
    self.assertEqual(deleter.deleter_step(), (True, str(files[1])))
    self.free.return_value += 1
    self.percent.return_value = 9.99
    self.assertEqual(deleter.deleter_step(), (True, str(files[0])))

  def test_locks_custom_folders_and_symlinks(self):
    active = self.segment(0, locked=True)
    other = self.root / "personal"
    other.mkdir()
    link = self.root / "00000000--1234567890--0"
    link.symlink_to(other, target_is_directory=True)
    self.assertEqual(deleter.deleter_step(), (True, None))
    self.assertTrue(all(p.exists() for p in (active, other, link)))

  def test_preserve_previous_two_and_delete_ordinary_first(self):
    clips = [self.segment(i) for i in range(4)]
    xattr_cache.setxattr(str(clips[2]), "user.preserve", b"1")
    self.assertEqual(deleter.deleter_step(), (True, str(clips[3])))
    self.assertTrue(all(p.exists() for p in clips[:3]))

  def test_external_lock_and_backpressure(self):
    src = self.segment(11)
    active = self.segment(1, self.ext, locked=True)
    self.segment(2, self.ext)
    self.mount.return_value = True
    self.assertEqual(deleter.deleter_step(), (True, None))
    self.assertTrue(active.exists() and src.exists())
    self.percent.side_effect = lambda default, path_type: 9 if path_type == "internal" else 20
    self.assertEqual(deleter.deleter_step(), (True, str(src)))
    self.assertTrue((self.ext / src.name / "ecamera.hevc").exists())
    self.assertTrue(active.exists())

  def test_failed_copy_retains_source(self):
    src = self.segment(1)
    self.mount.return_value = True
    self.percent.side_effect = lambda default, path_type: 9 if path_type == "internal" else 20
    with mock.patch.object(deleter.shutil, "move", side_effect=OSError("simulated unplug")), \
         mock.patch.object(deleter.cloudlog, "exception"):
      self.assertEqual(deleter.deleter_step(), (True, None))
    self.assertTrue(src.exists())
