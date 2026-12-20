"""Read one completed local clip, only with fresh ignition-off telemetry."""
import os
from pathlib import Path
import re
import subprocess
import time

import numpy as np
import raylib_nb as rl
from openpilot.common.hardware.hw import Paths
from openpilot.selfdrive.ui.ui_state import ui_state, device
from openpilot.system.ui.lib.application import gui_app, TextAlignment
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.widgets.label import gui_label

W, H = 480, 300
FRAME_BYTES = W * H * 3
SEGMENT = re.compile(r"([a-f0-9]{8}--[a-f0-9]{10})--([0-9]{1,10})")


def replay_allowed(state):
  sm = state.sm
  if state.ignition or not state.is_offroad() or not sm.all_checks(["deviceState", "pandaStates"]):
    return False
  ds = sm["deviceState"]
  pandas = sm["pandaStates"]
  return (not ds.started and ds.thermalStatus == "ok" and 0 < ds.memoryUsagePercent < 85 and
          len(pandas) > 0 and all(p.pandaType != "unknown" and not p.ignitionLine and not p.ignitionCan for p in pandas))


def latest_clip(root, cabin=False):
  filename, max_mb = ("dcamera.hevc", 192) if cabin else ("qcamera.ts", 16)
  newest, result = ("", -1), None
  with os.scandir(root) as entries:
    for entry in entries:
      match = SEGMENT.fullmatch(entry.name)
      if not match or not entry.is_dir(follow_symlinks=False):
        continue
      key = (match[1], int(match[2]))
      if key <= newest:
        continue
      path = Path(entry.path)
      clip = path / filename
      try:
        if (not clip.is_symlink() and clip.is_file() and 0 < clip.stat().st_size <= max_mb * 1024**2
            and not any(p.name.endswith(".lock") for p in path.iterdir())):
          newest, result = key, clip
      except OSError:
        continue
  return result


def decoder_args(clip):
  source = ["-f", "hevc", "-r", "20"] if Path(clip).name == "dcamera.hevc" else ["-f", "mpegts"]
  return ["ffmpeg", "-nostdin", "-v", "error", "-threads", "1", "-filter_threads", "1",
          "-protocol_whitelist", "file", *source, "-i", str(clip), "-an", "-sn", "-dn",
          "-t", "60", "-r", "10", "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-threads", "1", "-f", "rawvideo", "pipe:1"]


class RoadReplay(Widget):
  def __init__(self, cabin=False):
    super().__init__()
    self.cabin = cabin
    self.view = "cabin" if cabin else "road"
    self.process = self.texture = None
    self.frame = bytearray()
    self.last_frame = 0.0
    self.message = f"No completed {self.view} clip available"

  def show_event(self):
    super().show_event()
    self.start = time.monotonic()
    if not replay_allowed(ui_state):
      return
    try:
      clip = latest_clip(Paths.log_root(), self.cabin)
      if clip and replay_allowed(ui_state):
        self.process = subprocess.Popen(decoder_args(clip), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, bufsize=0)
        os.set_blocking(self.process.stdout.fileno(), False)
        self.message = f"Opening latest {self.view} clip"
    except OSError:
      self.stop()

  def stop(self):
    if self.process is not None:
      proc, self.process = self.process, None
      proc.stdout.close()
      if proc.poll() is None:
        proc.kill()
      try:
        proc.wait(timeout=0.1)
      except subprocess.TimeoutExpired:
        pass
    if self.texture is not None:
      rl.unload_texture(self.texture)
      self.texture = None
    self.frame.clear()
    self.message = "Replay unavailable"

  def hide_event(self):
    self.stop()
    super().hide_event()

  def _handle_mouse_release(self, _):
    if gui_app.get_active_widget() is self:
      gui_app.pop_widget()

  def pump(self, now):
    # Nonblocking pipe, at most one partial RGB frame and one GPU texture.
    if now - (self.last_frame or self.start) > 5:
      self.stop()
      return
    if now - self.last_frame < 0.095:
      return
    while len(self.frame) < FRAME_BYTES:
      block = self.process.stdout.read(FRAME_BYTES - len(self.frame))
      if block is None:
        return
      if not block:
        played = self.texture is not None
        self.stop()
        self.message = "Replay finished" if played else "Replay unavailable"
        return
      self.frame.extend(block)
    if self.texture is None:
      self.texture = rl.load_texture_from_image(rl.Image(None, W, H, 1, rl.PixelFormat.PIXELFORMAT_UNCOMPRESSED_R8G8B8))
    rl.update_texture(self.texture, np.frombuffer(self.frame, dtype=np.uint8).reshape(H, W, 3))
    self.frame = bytearray()
    self.last_frame = now
    self.message = f"Recorded {self.view} video"

  def _render(self, rect):
    now = time.monotonic()
    if not device.awake or not replay_allowed(ui_state) or now - self.start > 65:
      self.stop()
      self._handle_mouse_release(None)
      return
    if self.process is not None:
      try:
        self.pump(now)
      except (OSError, ValueError, RuntimeError):
        self.stop()
    rl.draw_rectangle_rec(rect, rl.BLACK)
    if self.texture is not None:
      scale = min(rect.width / W, (rect.height - 100) / H)
      rl.draw_texture_ex(self.texture, rl.Vector2(rect.x + (rect.width - W * scale) / 2, rect.y + 90), 0, scale, rl.WHITE)
    gui_label(rl.Rectangle(rect.x, rect.y, rect.width, 90), self.message + "    ·    Tap to close", font_size=46,
              alignment=TextAlignment.CENTER)
