"""Nonblocking, advisory-only camera side alerts for the ES bench build."""
import os
import subprocess
import sys
import time

from openpilot.sunnypilot.system.es_camera_worker import ACTIVE, BASE, MAX_AGE_NS, REPORT

MODULE = "openpilot.sunnypilot.system.es_camera_worker"
EDGE_DISABLED = BASE / "edge-off"


class EdgeCue:
  """Display-only road-edge indication. Does not modify lane change permission."""
  def __init__(self):
    self.enabled = not EDGE_DISABLED.is_file()
    self.side = self.frames = 0
    self.warning = False

  def select(self, value):
    try:
      BASE.mkdir(mode=0o700, exist_ok=True)
      if value:
        EDGE_DISABLED.unlink(missing_ok=True)
      else:
        EDGE_DISABLED.touch(mode=0o600)
      self.enabled = value
    except OSError:
      self.enabled = not EDGE_DISABLED.is_file()

  def update(self, state):
    sm = state.sm
    current = 0
    if (self.enabled and state.started and state.CP is not None and state.CP.carFingerprint == "LEXUS_ES_TSS2"
        and sm.all_checks(["modelV2", "carState"])):
      cs, model = sm["carState"], sm["modelV2"]
      if (cs.canValid and cs.gearShifter == "drive" and cs.vEgo >= 9 and cs.leftBlinker != cs.rightBlinker
          and len(model.roadEdgeStds) == 2 and len(model.roadEdges) == 2 and len(model.laneLineProbs) == 4):
        i = int(cs.rightBlinker)
        edge = model.roadEdges[i].y
        if (len(edge) and 0 < abs(edge[0]) < 4.78 and 0 <= model.roadEdgeStds[i] < 0.65
            and 0 <= model.laneLineProbs[i * 3] < 0.2):
          current = i + 1
    if current == 0 or current != self.side:
      self.frames = 0
    if current and sm.updated["modelV2"]:
      self.frames = min(20, self.frames + 1)
    self.side = current
    self.warning = self.frames >= 20


def eligible(state):
  cp = state.CP
  if not state.started or not state.ignition or cp is None or cp.carFingerprint != "LEXUS_ES_TSS2":
    return False
  sm = state.sm
  if not sm.all_checks(["deviceState", "modelV2", "carState", "driverStateV2"]):
    return False
  ds = sm["deviceState"]
  return (ds.started and ds.thermalStatus == "ok" and 0 < ds.memoryUsagePercent < 75
          and sm["carState"].canValid and 0 <= sm["modelV2"].frameDropPerc < 5)


def launch(mode):
  return subprocess.Popen([sys.executable, "-B", "-m", MODULE, mode], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0,
                          env={**os.environ, "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"})


class CameraAdvisory:
  def __init__(self):
    self.enabled = ACTIVE.is_file()
    self.pending = False
    self.failed = False
    self.proc = None
    self.warning = False
    self.next_start = self.last_poll = 0.
    self.last_positive = 0
    self.requesting = False

  def stop(self):
    self.warning = self.requesting = False
    self.last_positive = 0
    if self.proc is not None:
      child, self.proc = self.proc, None
      child.stdin.close()
      child.stdout.close()
      if child.poll() is None:
        child.kill()

  def select(self, enabled, state):
    if state.ignition or state.started:
      return
    try:
      self.stop()
      self.pending = self.enabled = self.failed = False
      ACTIVE.unlink(missing_ok=True)
      if enabled:
        self.proc = launch("prepare")
        self.pending = True
        self.next_start = 0.
    except OSError:
      self.failed = True

  def update(self, state):
    try:
      self._update(state, time.monotonic())
    except (OSError, ValueError, subprocess.SubprocessError):
      self.failed = True
      self.pending = self.enabled = False
      self.stop()

  def _update(self, state, now):
    if self.pending:
      if state.started or state.ignition:
        self.pending = False
        self.stop()
        ACTIVE.unlink(missing_ok=True)
      elif (code := self.proc.poll()) is not None:
        self.stop()
        self.pending = False
        self.enabled = code == 0 and ACTIVE.is_file()
        self.failed = not self.enabled
      return
    if not self.enabled or not eligible(state):
      if self.proc is not None:
        self.stop()
        self.next_start = now + 15.
      return
    if self.proc is None:
      if now < self.next_start:
        return
      self.proc = launch("run")
      os.set_blocking(self.proc.stdout.fileno(), False)
      os.set_blocking(self.proc.stdin.fileno(), False)
      self.next_start = now + 60.
    if self.proc.poll() is not None:
      self.stop()
      self.failed = True
      self.next_start = now + 60.
      return
    cs = state.sm["carState"]
    request = (cs.leftBlinker != cs.rightBlinker and cs.gearShifter == "drive" and cs.vEgo > 2.0)
    if request != self.requesting or (request and now - self.last_poll >= 0.25):
      self.proc.stdin.write(b"1" if request else b"0")
      self.last_poll = now
      self.requesting = request
    data = self.proc.stdout.read(REPORT.size * 32)
    if data and len(data) % REPORT.size == 0:
      stamp, positive = REPORT.unpack(data[-REPORT.size:])
      self.last_positive = stamp if positive else 0
      self.failed = False
    if not request:
      self.last_positive = 0
    age = time.clock_gettime_ns(time.CLOCK_BOOTTIME) - self.last_positive
    self.warning = request and self.last_positive > 0 and 0 <= age < MAX_AGE_NS
