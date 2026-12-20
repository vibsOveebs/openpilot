"""Optional, isolated inference. Never transmit or persist images, or write to a vehicle bus."""
import hashlib
import os
from pathlib import Path
import resource
import select
import shutil
import signal
import struct
import sys
import time
import urllib.request
import zipfile

BASE = Path("/data/es3x-camera")
ASSETS = BASE / "vasm-4b7f46a-ort-1232"
ACTIVE = BASE / "enabled"
MODEL_URL = ("https://raw.githubusercontent.com/ajouatom/openpilot/4b7f46aabe8598c0e1e4fb14a7da2e6fdf2a24fa/"
             "openpilot/selfdrive/carrot/xiaoge/assets/v_asm_model.onnx")
MODEL_HASH = "5d20cdbb457ba18db51a537ee2e305bbe442264b1613956068d473e35d15900d"
RUNTIME_URL = ("https://files.pythonhosted.org/packages/3c/35/4e40f2fba272a6698d62be2cd21ddc3675edfc1a4b9ddefcc4648f115315/"
               "onnxruntime-1.23.2-cp312-cp312-manylinux_2_27_aarch64.manylinux_2_28_aarch64.whl")
RUNTIME_HASH = "76ff670550dc23e58ea9bc53b5149b99a44e63b34b524f7b8547469aaa0dcb8c"
REPORT = struct.Struct("!Q?")
MAX_AGE_NS = 450_000_000
# Approximate window masks from CarrotPilot V-ASM. Never infer which side is safe.
WINDOWS = (((0, 550), (550, 480), (650, 950), (0, 1200)),
           ((1378, 480), (1927, 550), (1927, 1200), (1278, 950)))


def download(url, dest, digest, size):
  check = hashlib.sha256()
  with urllib.request.urlopen(url, timeout=15) as stream, dest.open("xb") as out:
    while data := stream.read(128 * 1024):
      if out.tell() + len(data) > size:
        raise ValueError("Oversize camera asset")
      check.update(data)
      out.write(data)
    if out.tell() != size or check.hexdigest() != digest:
      raise ValueError("Camera asset mismatch")


def prepare():
  BASE.mkdir(mode=0o700, exist_ok=True)
  space = shutil.disk_usage(BASE)
  if space.free < max(6 * 1024**3, 0.11 * space.total):
    raise OSError("Insufficient storage for camera assets")
  # Reuse a fixed staging directory only for this version. Interrupted installs
  # must not accumulate unbounded copies or activate half-installed code.
  import fcntl
  with (BASE / "install.lock").open("a") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if not ASSETS.exists():
      stage = BASE / (ASSETS.name + ".partial")
      if stage.exists():
        shutil.rmtree(stage)
      stage.mkdir(mode=0o700)
      wheel = stage / "runtime.whl"
      try:
        download(MODEL_URL, stage / "model.onnx", MODEL_HASH, 6166229)
        download(RUNTIME_URL, wheel, RUNTIME_HASH, 15226915)
        # Extract only the pinned wheel. No shell, installation hooks or system package changes.
        with zipfile.ZipFile(wheel) as archive:
          archive.extractall(stage)
        wheel.unlink()
        stage.rename(ASSETS)
      finally:
        if stage.exists():
          shutil.rmtree(stage)
  engine = Engine()
  import numpy as np
  engine.score(np.zeros((1, 3, 352, 352), dtype=np.float32))
  ACTIVE.touch(mode=0o600)


class Engine:
  def __init__(self):
    sys.path.insert(0, str(ASSETS))
    import onnxruntime as ort
    options = ort.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    options.enable_cpu_mem_arena = False
    options.add_session_config_entry("session.intra_op.allow_spinning", "0")
    model = (ASSETS / "model.onnx").read_bytes()
    if hashlib.sha256(model).hexdigest() != MODEL_HASH:
      raise ValueError("Unrecognized side camera model")
    self.session = ort.InferenceSession(model, sess_options=options, providers=["CPUExecutionProvider"])

  def score(self, pixels):
    import numpy as np
    scores = self.session.run(["output0"], {"images": pixels})[0]
    if scores.shape != (1, 3) or not np.isfinite(scores).all() or not (0 <= scores[0, 1] <= 1):
      raise ValueError("Invalid side camera scores")
    return float(scores[0, 1])


class Window:
  """Sample only the two window regions of a padded NV12 frame."""
  def __init__(self, polygon, width, height, stride, offset):
    import numpy as np
    from PIL import Image, ImageDraw
    if (width, height) not in ((1928, 1208), (1344, 760)) or stride < width or offset < stride * height:
      raise ValueError("Unknown cabin frame layout")
    points = [(x * width / 1928, y * height / 1208) for x, y in polygon]
    x0, y0 = map(min, zip(*points))
    x1, y1 = map(max, zip(*points))
    ratio = 351 / max(x1 - x0, y1 - y0)
    pad_x, pad_y = (351 - ratio * (x1-x0))/2, (351 - ratio * (y1-y0))/2
    mask = Image.new("L", (352, 352))
    ImageDraw.Draw(mask).polygon([((x-x0)*ratio+pad_x, (y-y0)*ratio+pad_y) for x, y in points], fill=1)
    self.row, self.col = np.nonzero(np.asarray(mask))
    x = np.clip(np.rint((self.col-pad_x)/ratio+x0).astype(np.int32), 0, width-1)
    y = np.clip(np.rint((self.row-pad_y)/ratio+y0).astype(np.int32), 0, height-1)
    self.y = y * stride + x
    self.uv = offset + (y//2)*stride + (x//2)*2
    self.pixels = np.zeros((1, 3, 352, 352), dtype=np.float32)

  def pixels_from(self, frame):
    import numpy as np
    buf = np.frombuffer(frame, dtype=np.uint8)
    y = (buf[self.y].astype(np.float32) - 16) * 1.164
    u = buf[self.uv].astype(np.float32) - 128
    v = buf[self.uv + 1].astype(np.float32) - 128
    rgb = np.stack((y+1.596*v, y-0.392*u-0.813*v, y+2.017*u), axis=1)
    self.pixels[0, :, self.row, self.col] = np.clip(rgb, 0, 255) / 255
    return self.pixels


def run():
  from msgq.visionipc import VisionIpcClient
  from openpilot.cereal.visionipc import VisionStreamType
  engine = Engine()
  client = VisionIpcClient("camerad", VisionStreamType.VISION_STREAM_CABIN, True)
  if not client.connect(False):
    return
  shape = None
  last = 0
  streaks = [0, 0]
  while ACTIVE.exists() and os.getppid() != 1:
    # No inference unless requested by the UI. Drain superseded requests.
    if not select.select([0], [], [], 3)[0]:
      continue
    request = os.read(0, 512)
    if not request:
      return
    if request[-1:] != b"1":
      streaks = [0, 0]
      continue
    frame = client.recv(timeout_ms=80)
    stamp = client.timestamp_sof
    # camerad supplies frame ID and timestamps, leaving the unused VIPC valid field zero.
    if (frame is None or frame.frame_id != client.frame_id or stamp <= last
        or not 0 <= time.clock_gettime_ns(time.CLOCK_BOOTTIME) - stamp < MAX_AGE_NS):
      streaks = [0, 0]
      continue
    if stamp - last > 650_000_000:
      streaks = [0, 0]
    last = stamp
    layout = (frame.width, frame.height, frame.stride, frame.uv_offset)
    if shape is None:
      shape = layout
      windows = [Window(p, *shape) for p in WINDOWS]
    if layout != shape:
      return
    for i, window in enumerate(windows):
      score = engine.score(window.pixels_from(frame.data))
      streaks[i] = min(2, streaks[i] + 1) if score >= 0.94 else 0
    fresh = frame.frame_id == client.frame_id and 0 <= time.clock_gettime_ns(time.CLOCK_BOOTTIME) - stamp < MAX_AGE_NS
    os.write(1, REPORT.pack(stamp, fresh and max(streaks) >= 2))


if __name__ == "__main__":
  resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
  os.sched_setscheduler(0, os.SCHED_OTHER, os.sched_param(0))
  os.nice(15)
  if sys.argv[1:] == ["prepare"]:
    signal.alarm(150)
    prepare()
  elif sys.argv[1:] == ["run"]:
    run()
