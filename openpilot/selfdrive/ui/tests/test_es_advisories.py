"""Simulated advisory signals only. No network, camera recording, or vehicle output."""
from pathlib import Path
import tempfile
from types import SimpleNamespace as Obj
from unittest import TestCase, mock

from openpilot.selfdrive.ui.sunnypilot import es_camera as camera
from openpilot.sunnypilot.selfdrive.controls.lib.e2e_alerts_helper import E2EAlertsHelper
from openpilot.sunnypilot.system import es_camera_worker as worker


class Signals(dict):
  fresh = True
  updated = {"modelV2": True}

  def all_checks(self, names):
    return self.fresh


class TestAdvisories(TestCase):
  def setUp(self):
    self.car = Obj(leftBlinker=True, rightBlinker=False, vEgo=16, standstill=False, gasPressed=False, gearShifter="drive", canValid=True)
    self.model = Obj(frameDropPerc=0., roadEdgeStds=[.1, .1], roadEdges=[Obj(y=[-2]), Obj(y=[2])],
                     laneLineProbs=[.1, .9, .9, .1], position=Obj(x=[12.]))
    self.ds = Obj(started=True, thermalStatus="ok", memoryUsagePercent=48)
    self.sm = Signals(carState=self.car, deviceState=self.ds, modelV2=self.model, carControl=Obj(enabled=False),
                      radarState=Obj(leadOne=Obj(present=False, dRel=0.)))
    self.state = Obj(started=True, ignition=True, sm=self.sm, CP=Obj(carFingerprint="LEXUS_ES_TSS2"))

  def test_edge_filter(self):
    edge = camera.EdgeCue()
    edge.enabled = True
    for _ in range(19):
      edge.update(self.state)
    self.assertFalse(edge.warning)
    edge.update(self.state)
    self.assertTrue(edge.warning)
    self.car.leftBlinker, self.car.rightBlinker = False, True
    edge.update(self.state)
    self.assertFalse(edge.warning)
    for _ in range(20):
      edge.update(self.state)
    self.assertTrue(edge.warning)
    self.sm.fresh = False
    edge.update(self.state)
    self.assertFalse(edge.warning)
    self.sm.fresh = True
    self.model.roadEdges = []
    for _ in range(25):
      edge.update(self.state)
    self.assertFalse(edge.warning)

  def test_thermal_and_resource_limits(self):
    self.assertTrue(camera.eligible(self.state))
    for obj, field, value in [(self.state, "started", False), (self.state, "ignition", False), (self.state, "CP", None),
                              (self.car, "canValid", False), (self.model, "frameDropPerc", 5), (self.sm, "fresh", False),
                              (self.ds, "thermalStatus", "overheated"), (self.ds, "memoryUsagePercent", 75)]:
      with mock.patch.object(obj, field, value):
        self.assertFalse(camera.eligible(self.state))

  def test_camera_expiry_and_shutdown(self):
    c = camera.CameraAdvisory()
    proc = mock.Mock()
    c.enabled, c.proc = True, proc
    proc.poll.return_value = None
    stamp = 10**10
    proc.stdout.read.side_effect = [worker.REPORT.pack(stamp, True), None, worker.REPORT.pack(stamp, True)]
    with mock.patch.object(camera.time, "clock_gettime_ns", side_effect=[stamp, stamp+worker.MAX_AGE_NS, stamp]):
      c.update(self.state)
      self.assertTrue(c.warning)
      c.update(self.state)
      self.assertFalse(c.warning)
      self.car.rightBlinker = True
      c.update(self.state)
      self.assertFalse(c.warning)
      self.state.ignition = False
      c.update(self.state)
      self.assertIsNone(c.proc)
      proc.kill.assert_called_once()

  def test_camera_worker_requires_repeated_fresh_detections(self):
    import msgq.visionipc as vision
    from openpilot.cereal.visionipc import VisionStreamType
    timestamps = [10**10 + i * 250_000_000 for i in range(5)]
    client = mock.Mock(valid=False)
    frame = Obj(width=1928, height=1208, stride=2048, uv_offset=2048 * 1216, data=b"", frame_id=1)
    times = iter(timestamps)
    def receive(timeout_ms):
      client.timestamp_sof = next(times)
      client.frame_id = frame.frame_id = client.timestamp_sof // 1000
      return frame
    client.recv.side_effect = receive
    ticks = [tick for i, ts in enumerate(timestamps) for tick in [ts, ts + (worker.MAX_AGE_NS if i == 3 else 1)]]
    with mock.patch.object(vision, "VisionIpcClient", return_value=client) as stream, \
         mock.patch.object(worker, "Engine") as engine, mock.patch.object(worker, "Window"), \
         mock.patch.object(worker, "ACTIVE") as active, mock.patch.object(worker.time, "clock_gettime_ns", side_effect=ticks), \
         mock.patch.object(worker.select, "select", return_value=([0], [], [])), \
         mock.patch.object(worker.os, "read", side_effect=[b"1", b"1", b"0", b"1", b"1", b"1", b""]), \
         mock.patch.object(worker.os, "write") as emit:
      active.exists.return_value = True
      engine.return_value.score.side_effect = [.98, .01] * 4 + [.12, .12]
      worker.run()
      stream.assert_called_once_with("camerad", VisionStreamType.VISION_STREAM_CABIN, True)
      self.assertEqual([worker.REPORT.unpack(call.args[1])[1] for call in emit.call_args_list],
                       [False, True, False, False, False])

  def test_download_cancel_and_off(self):
    with tempfile.TemporaryDirectory() as td, mock.patch.object(camera, "ACTIVE", Path(td) / "enabled"), \
         mock.patch.object(camera, "launch") as spawn:
      c = camera.CameraAdvisory()
      c.update(self.state)
      c.select(True, self.state)
      spawn.assert_not_called()
      self.state.ignition = self.state.started = False
      c.select(True, self.state)
      self.assertTrue(c.pending)
      self.state.ignition = True
      c.update(self.state)
      self.assertFalse(c.pending or c.enabled or c.warning)
      self.state.ignition = False
      c.select(True, self.state)
      camera.ACTIVE.touch()
      spawn.return_value.poll.return_value = 0
      c.update(self.state)
      self.assertTrue(c.enabled)
      c.select(False, self.state)
      self.assertFalse(c.enabled or camera.ACTIVE.exists())

  def test_download_size_and_digest(self):
    import io
    with tempfile.TemporaryDirectory() as td:
      for i, size in enumerate([1, 3]):
        with mock.patch.object(worker.urllib.request, "urlopen", return_value=io.BytesIO(b"bad")), self.assertRaises(ValueError):
          worker.download("unused", Path(td) / str(i), worker.MODEL_HASH, size)

  def test_recording_gate(self):
    from openpilot.system.manager.process_config import managed_processes
    cp = Obj(notCar=False)
    for started in (False, True):
      for name in ("loggerd", "encoderd"):
        self.assertEqual(managed_processes[name].should_run(started, mock.Mock(), cp), started)

  def path_sequence(self, enabled=True, initially_short=True, invalidate=None):
    params = mock.Mock()
    params.get_bool.side_effect = lambda key: enabled and key == "GreenLightAlert"
    with mock.patch("openpilot.sunnypilot.selfdrive.controls.lib.e2e_alerts_helper.Params", return_value=params):
      helper = E2EAlertsHelper()
    events = mock.Mock()
    self.car.standstill, self.car.vEgo = False, 15
    self.model.position.x = [15.] if initially_short else [70.]
    for _ in range(10):
      helper.update(self.sm, events)
    self.car.standstill, self.car.vEgo = True, 0.
    for _ in range(78):
      helper.update(self.sm, events)
    events.add.assert_not_called()
    self.model.position.x = [72.]
    for _ in range(4):
      helper.update(self.sm, events)
    events.add.assert_not_called()
    if invalidate:
      invalidate()
    for _ in range(65):
      helper.update(self.sm, events)
    return events.add.call_count

  def test_check_traffic_once(self):
    self.assertEqual(self.path_sequence(), 1)

  def test_unchanged_path_or_disabled(self):
    self.assertEqual(self.path_sequence(initially_short=False), 0)
    self.assertEqual(self.path_sequence(enabled=False), 0)

  def test_stale_or_missing_data(self):
    self.assertEqual(self.path_sequence(invalidate=lambda: setattr(self.model.position, "x", [])), 0)
    self.assertEqual(self.path_sequence(invalidate=lambda: setattr(self.sm, "fresh", False)), 0)

  def test_lead_or_gas_suppresses_cue(self):
    self.assertEqual(self.path_sequence(invalidate=lambda: setattr(self.car, "gasPressed", True)), 0)
    self.car.gasPressed = False
    self.assertEqual(self.path_sequence(invalidate=lambda: setattr(self.sm["radarState"].leadOne, "present", True)), 0)
