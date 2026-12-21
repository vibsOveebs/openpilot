"""Local recording policy for the ES 3X branch. No network or UI dependencies."""
import os
from pathlib import Path
import re

from openpilot.common.hardware import PC
from openpilot.common.hardware.hw import Paths
from openpilot.common.params import Params

PRIVATE = Path(Paths.comma_home() if PC else "/data") / "es3x-private"
RECORDING_DEFAULTS = {"RecordFront": True, "RecordAudio": True}
BLOCKED_SERVICES = frozenset({
  "uploader", "sunnylink_uploader", "manage_athenad", "manage_sunnylinkd", "webrtcd",
  "stream_encoderd", "copyparty-sfx", "backup_manager", "sunnylink_registration_manager", "statsd_sp",
})


def reject_sharing():
  # Also protect against direct service launches outside manager.
  raise PermissionError("Recording transfers and remote access are disabled on the ES 3X branch")


def prepare_storage(root=PRIVATE):
  # Keep the whole route, including thumbnails and logs, out of other forks' upload roots.
  for path in (root, root / "routes", root / "settings"):
    path.mkdir(mode=0o700, exist_ok=True)
    if path.is_symlink() or not path.is_dir() or path.stat().st_uid != os.geteuid():
      raise PermissionError(f"Unsafe private recording path {path}")
    path.chmod(0o700)
  os.environ["LOG_ROOT"] = str(root / "routes")


def recording_settings():
  return Params(str(PRIVATE / "settings"))


def set_cabin_recording(local, enabled):
  # A cabin opt-out also clears the mic choice. Re-enabling video alone stays silent.
  if not enabled:
    local.put_bool("RecordAudio", False, block=True)
  local.put_bool("RecordFront", enabled, block=True)


def initialize_recording(params, local):
  for key, default in RECORDING_DEFAULTS.items():
    if local.get(key) is None:
      local.put_bool(key, default, block=True)
  if not local.get_bool("RecordFront") and local.get_bool("RecordAudio"):
    local.put_bool("RecordAudio", False, block=True)
  for key in ("SunnylinkEnabled", "EnableSunnylinkUploader", "EnableCopyparty", "OnroadUploads", "IsLiveStreaming"):
    if params.get(key) is not False:
      params.put_bool(key, False, block=True)
  configure_logger(params, local, False)


def configure_logger(params, local, started):
  # These are shared across installations. Give the prebuilt logger its flags
  # only during an onroad session. Never store our preferences as upload consent.
  cabin = started and local.get_bool("RecordFront")
  for key, enabled in (("RecordFront", cabin), ("RecordAudio", cabin and local.get_bool("RecordAudio"))):
    if params.get_bool(key) != enabled:
      params.put_bool(key, enabled, block=True)
  if not started:
    # Native bookmarks also enqueue route IDs for Athena. Keep local xattrs only.
    params.remove("AthenadRecentlyViewedRoutes")


def recover_locks(root):
  # The upstream uploader used to do this. Run before any writers, only for
  # native segment names and known lock files in the private directory.
  for segment in root.iterdir():
    if segment.is_symlink() or not re.fullmatch(r"[0-9a-f]{8}--[0-9a-f]{10}--[0-9]{1,10}", segment.name):
      continue
    if segment.is_dir():
      for name in ("rlog", "fcamera.hevc", "ecamera.hevc", "dcamera.hevc", "qcamera.ts"):
        lock = segment / (name + ".lock")
        if not lock.is_symlink() and lock.is_file():
          lock.unlink(missing_ok=True)
