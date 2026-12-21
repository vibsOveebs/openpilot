"""Offline recording tests. Never access real routes or an upload server."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

from openpilot.common.params import Params
from openpilot.common.hardware.hw import Paths
from openpilot.sunnypilot.system import es_privacy as privacy
from openpilot.system.loggerd import deleter
from openpilot.system.manager.process_config import managed_processes, procs


class TestPrivateRecording(TestCase):
  def setUp(self):
    self.base = Path(self.enterContext(TemporaryDirectory()))
    self.enterContext(mock.patch.dict(os.environ))
    self.root = self.base / "private"
    privacy.prepare_storage(self.root)
    self.routes = self.root / "routes"
    self.params = Params(str(self.base / "params"))
    self.local = Params(str(self.root / "settings"))

  def test_default_onroad_and_offroad(self):
    for key in ("RecordAudio", "RecordFront", "OnroadUploads", "EnableSunnylinkUploader", "EnableCopyparty",
                "SunnylinkEnabled", "IsLiveStreaming"):
      self.params.put_bool(key, True, block=True)
    privacy.initialize_recording(self.params, self.local)
    for key in ("RecordAudio", "RecordFront", "OnroadUploads", "EnableSunnylinkUploader", "EnableCopyparty",
                "SunnylinkEnabled", "IsLiveStreaming"):
      self.assertFalse(self.params.get_bool(key))
    privacy.configure_logger(self.params, self.local, True)
    self.assertTrue(self.params.get_bool("RecordFront"))
    self.assertTrue(self.params.get_bool("RecordAudio"))
    self.params.put("AthenadRecentlyViewedRoutes", "local-test", block=True)
    privacy.configure_logger(self.params, self.local, False)
    self.assertFalse(self.params.get_bool("RecordFront"))
    self.assertFalse(self.params.get_bool("RecordAudio"))
    self.assertIsNone(self.params.get("AthenadRecentlyViewedRoutes"))
    self.assertTrue(self.local.get_bool("RecordFront"))

  def test_opt_out_survives_reboot_and_old_lock(self):
    self.params.put_bool("RecordFrontLock", True, block=True)
    self.local.put_bool("RecordFront", False, block=True)
    self.local.put_bool("RecordAudio", True, block=True)
    local = Params(str(self.root / "settings"))
    privacy.initialize_recording(self.params, local)
    for key in ("SunnylinkEnabled", "OnroadUploads", "EnableCopyparty", "EnableSunnylinkUploader"):
      self.assertIs(self.params.get(key), False)
    privacy.configure_logger(self.params, local, True)
    self.assertFalse(self.params.get_bool("RecordFront"))
    self.assertFalse(self.params.get_bool("RecordAudio"))
    self.assertFalse(local.get_bool("RecordAudio"))
    privacy.configure_logger(self.params, local, False)
    self.assertFalse(self.params.get_bool("RecordAudio"))

  def test_saved_audio_off_survives_update_and_ignition_cycles(self):
    self.local.put_bool("RecordFront", True, block=True)
    self.local.put_bool("RecordAudio", False, block=True)
    for _ in range(2):
      privacy.initialize_recording(self.params, self.local)
      privacy.configure_logger(self.params, self.local, True)
      self.assertTrue(self.params.get_bool("RecordFront"))
      self.assertFalse(self.params.get_bool("RecordAudio"))
      privacy.configure_logger(self.params, self.local, False)

  def test_cabin_off_disables_mic_even_with_inconsistent_settings(self):
    privacy.initialize_recording(self.params, self.local)
    privacy.set_cabin_recording(self.local, False)
    self.assertFalse(self.local.get_bool("RecordAudio"))
    self.local.put_bool("RecordAudio", True, block=True)
    privacy.configure_logger(self.params, self.local, True)
    self.assertFalse(self.params.get_bool("RecordAudio"))
    privacy.set_cabin_recording(self.local, False)
    privacy.set_cabin_recording(self.local, True)
    privacy.configure_logger(self.params, self.local, True)
    self.assertTrue(self.params.get_bool("RecordFront"))
    self.assertFalse(self.params.get_bool("RecordAudio"))

  def test_recording_services_follow_session_without_cruise_or_gear_data(self):
    from types import SimpleNamespace
    car = SimpleNamespace(notCar=False)
    privacy.initialize_recording(self.params, self.local)
    for started in (False, True, False, True, False):
      privacy.configure_logger(self.params, self.local, started)
      for key in ("RecordFront", "RecordAudio"):
        self.assertEqual(self.params.get_bool(key), started)
      for name in ("micd", "loggerd", "encoderd", "camerad"):
        self.assertEqual(managed_processes[name].should_run(started, self.params, car), started)

  def test_storage(self):
    self.assertEqual(Path(Paths.log_root()), self.routes)
    for path in (self.root, self.routes, self.root / "settings"):
      self.assertEqual(path.stat().st_mode & 0o777, 0o700)
    alias = self.base / "alias"
    alias.symlink_to(self.root)
    with self.assertRaises(PermissionError):
      privacy.prepare_storage(alias)

  def test_never_schedule_sharing(self):
    for name in ("uploader", "sunnylink_uploader", "manage_athenad", "manage_sunnylinkd", "stream_encoderd",
                 "webrtcd", "copyparty-sfx", "backup_manager", "statsd_sp", "sunnylink_registration_manager"):
      self.assertNotIn(name, managed_processes)
      self.assertNotIn(name, [p.name for p in procs])
    for name in ("loggerd", "encoderd", "dmonitoringd", "dmonitoringmodeld", "deleter"):
      self.assertIn(name, managed_processes)

  def test_reject_direct_upload_before_network(self):
    from openpilot.system.loggerd import uploader
    from openpilot.sunnypilot.sunnylink import uploader as sunny
    with mock.patch("requests.sessions.Session.request") as request:
      for module in (uploader, sunny):
        with self.assertRaises(PermissionError):
          module.main()
        for fn in ("fcamera.hevc", "ecamera.hevc", "dcamera.hevc", "qcamera.ts", "qlog.zst", "rlog.zst", "unknown"):
          with self.assertRaises(PermissionError):
            module.Uploader.do_upload(None, fn, str(self.routes / fn))
      request.assert_not_called()

  def test_remote_access(self):
    from openpilot.system.athena import athenad, manage_athenad
    from openpilot.sunnypilot.sunnylink.athena import sunnylinkd
    from openpilot.system.webrtc import webrtcd
    with mock.patch("requests.sessions.Session.request") as request:
      for entry in (athenad.main, manage_athenad.main, sunnylinkd.main, webrtcd.main,
                    lambda: athenad.uploadFilesToUrls([]), lambda: athenad._do_upload(None),
                    lambda: athenad.startStream("", True)):
        with self.assertRaises(PermissionError):
          entry()
      request.assert_not_called()

  def test_no_external_archiving(self):
    event = mock.Mock()
    event.is_set.side_effect = [False, False, True]
    with mock.patch.object(deleter, "deleter_step", return_value=(True, "segment")) as step:
      deleter.deleter_thread(event)
      self.assertEqual(step.call_args_list, [mock.call(allow_external=False)] * 2)

  def test_stale_locks_and_cabin_replay(self):
    from openpilot.selfdrive.ui.sunnypilot.layouts.settings.es_replay import latest_clip, decoder_args
    segment = self.routes / "00000001--0123456789--12"
    segment.mkdir()
    clip = segment / "dcamera.hevc"
    clip.write_bytes(b"sample")
    (segment / "dcamera.hevc.lock").touch()
    (segment / "rlog.lock").touch()
    outsider = self.base / "rlog.lock"
    outsider.touch()
    (self.routes / "00000002--0123456789--0").symlink_to(self.base)
    self.assertIsNone(latest_clip(self.routes, True))
    privacy.recover_locks(self.routes)
    self.assertTrue(outsider.exists())
    self.assertEqual(latest_clip(self.routes, True), clip)
    self.assertIsNone(latest_clip(self.routes))
    args = decoder_args(clip)
    self.assertIn("hevc", args)
    self.assertEqual(args[args.index("-protocol_whitelist") + 1], "file")
    self.assertIn("-an", args)
    self.assertIn("mpegts", decoder_args(segment / "qcamera.ts"))
    with clip.open("ab") as f:
      f.truncate(193 * 1024**2)
    self.assertIsNone(latest_clip(self.routes, True))

  def test_transfer_is_manual_and_one_camera_only(self):
    import io
    import hashlib
    from openpilot.sunnypilot.system import es_send
    folder = self.routes / "00000001--0123456789--0"
    folder.mkdir()
    for file in es_send.VIEWS.values():
      (folder / file).write_bytes(b"synthetic")
    (folder / "rlog.lock").touch()
    self.assertEqual(es_send.clips(self.routes, "Cabin"), [])
    (folder / "rlog.lock").unlink()
    path, = es_send.clips(self.routes, "Cabin")
    with mock.patch.object(es_send.subprocess, "Popen") as process:
      peer = mock.Mock()
      with self.assertRaises(InterruptedError):
        es_send.send_clip(peer, path, "Cabin", lambda: False)
      with self.assertRaises(ValueError):
        es_send.send_clip(peer, path, "Road", lambda: True)
      peer.sendall.assert_not_called()
      process.assert_not_called()
      peer.recv.return_value = b"K"
      process.return_value.wait.return_value = 0
      process.return_value.stdout = io.BytesIO(b"synthetic")
      es_send.send_clip(peer, path, "Cabin", lambda: True)
      args, = process.call_args.args
      self.assertEqual(args[args.index("-i")+1], str(path))
      self.assertIn("-an", args)
      peer.sendall.assert_called_with(bytes(4) + hashlib.sha256(b"synthetic").digest())

  def test_transfer_requires_two_approvals_and_fresh_ui(self):
    from openpilot.sunnypilot.system import es_send
    with mock.patch.object(es_send, "gateway", return_value="192.168.1.1"), \
         mock.patch.object(es_send.socket, "create_connection") as connect, \
         mock.patch.object(es_send.ssl, "SSLContext") as context, mock.patch.object(es_send, "send_clip") as send:
      session = es_send.Transfer()
      connect.assert_not_called()
      peer = context.return_value.wrap_socket.return_value.__enter__.return_value
      peer.getpeercert.return_value = b"certificate"
      peer.recv.return_value = bytes(32)
      session.heartbeat -= 2
      session.run(None, "Cabin")
      send.assert_not_called()
      for result in (b"N", b"Y"):
        session = es_send.Transfer()
        session.confirm.set()
        peer.recv.side_effect = [bytes(32), result]
        session.run(None, "Cabin")
        self.assertEqual(len(session.code), 19)
        self.assertEqual(send.call_count, int(result == b"Y"))
      session.stop()
      self.assertFalse(session.allowed())

  def test_gateway_restricts_to_private_wifi(self):
    from openpilot.sunnypilot.system import es_send
    with mock.patch.object(es_send.subprocess, "check_output", return_value=b'[{"gateway":"192.168.43.1"}]') as ip:
      self.assertEqual(es_send.gateway(), "192.168.43.1")
      self.assertEqual(ip.call_args.args[0][-1], "wlan0")
      ip.return_value = b'[{"gateway":"8.8.8.8"}]'
      with self.assertRaises(ValueError):
        es_send.gateway()
