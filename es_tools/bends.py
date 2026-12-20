"""Local ES bend diagnostics. Reads individual rlog.zst files. No vehicle or network I/O."""
import argparse
from collections import defaultdict
from pathlib import Path
import json

import numpy as np


def records(path):
  import zstandard
  from openpilot.cereal import log
  if path.name != "rlog.zst" or not path.is_file() or path.is_symlink():
    raise ValueError("Provide a local rlog.zst file")
  with path.open("rb") as f, zstandard.ZstdDecompressor().stream_reader(f) as stream:
    # Cap'n Proto's read_multiple requires a file descriptor. Read individual
    # messages instead, bounding both the segment table and payload.
    import struct
    while header := stream.read(8):
      count, first = struct.unpack("<II", header)
      if count > 511:
        raise ValueError("Invalid segment count")
      table = stream.read(4 * (count + count % 2))
      words = first + sum(struct.unpack_from(f"<{count}I", table))
      if words > 4_000_000:
        raise ValueError("Oversize log event")
      with log.Event.from_bytes(header + table + stream.read(8 * words)) as event:
        yield event


def samples(events):
  latest = {}
  excluded_until = 0.
  for msg in events:
    name = msg.which()
    now = msg.logMonoTime * 1e-9
    if name in ("carState", "carControl", "controlsState", "carOutput"):
      latest.pop(name, None)
      if msg.valid:
        latest[name] = (now, getattr(msg, name))
      if name == "carState" and (msg.carState.leftBlinker or msg.carState.rightBlinker or msg.carState.steeringPressed):
        excluded_until = now + 3
    if name != "modelV2" or not msg.valid or now < excluded_until or len(latest) != 4:
      continue
    if any(not 0 <= now - t <= .15 for t, _ in latest.values()):
      continue
    car, cc, ctl, out = (latest[k][1] for k in ("carState", "carControl", "controlsState", "carOutput"))
    m = msg.modelV2
    if not (cc.latActive and car.canValid and car.vEgo >= 20 and m.meta.laneChangeState == "off"):
      continue
    if len(m.laneLines) < 3 or len(m.laneLineProbs) < 3 or not all(m.laneLineProbs[i] >= .8 and len(m.laneLines[i].y) for i in (1, 2)):
      continue
    l, r = (m.laneLines[i].y[0] for i in (1, 2))
    if not (l < 0 < r and 2.8 <= r-l <= 4.5):
      continue
    desired, actual = ctl.desiredCurvature * car.vEgo**2, ctl.curvature * car.vEgo**2
    torque = abs(out.actuatorsOutput.torque)
    if not np.isfinite([desired, actual, torque]).all():
      continue
    # Device coordinates are positive right. A lane center to the right of
    # the camera gives a positive leftward camera bias. Mount offset matters.
    yield now, desired, actual, (l+r)*50, min(-l, r), torque


def report(frames):
  groups = defaultdict(list)
  prev = None
  for row in frames:
    t, target, actual, bias, line, torque = row
    side = "left" if target < -.35 else "right" if target > .35 else "straight_or_transition"
    step = None
    if prev and prev[0] == side and .025 <= t-prev[1] <= .10:
      step = abs(target-prev[2]) / (t-prev[1])
    prev = side, t, target
    groups[side].append((bias, line, abs(target-actual), torque, step))
  result = {}
  for group, data in groups.items():
    bias, line, err, torque, rate = zip(*data)
    rates = [v for v in rate if v is not None]
    result[group] = dict(samples=len(data), median_camera_left_cm=round(float(np.median(bias)), 2),
                         min_camera_to_line_m=round(min(line), 3),
                         p95_tracking_gap_mps2=round(float(np.percentile(err, 95)), 3),
                         p95_request_rate_mps3=round(float(np.percentile(rates, 95)), 3) if rates else None,
                         near_full_command_pct=round(100 * float(np.mean(np.array(torque) >= .98)), 2))
  return result


def bench():
  """Compare model-only vs optional Blendful against mirrored synthetic lane geometry."""
  from openpilot.sunnypilot.modeld_v2.blendful import Blendful, X_IDXS
  from openpilot.selfdrive.controls.lib.drive_helpers import clip_curvature, smooth_value
  results = []
  for speed in (22., 28., 32.):
    for sign in (-1, 1):
      for enabled, tau in ((False, 0.), (True, 0.), (True, .10)):
        helper = Blendful()
        x = X_IDXS
        lines = np.zeros((1, 4, len(x), 1))
        inputs = dict(lane_lines=lines, lane_lines_stds=np.full_like(lines, .16),
                      lane_lines_prob=np.full((1, 8), .97), plan=np.zeros((1, len(x), 2)))
        inputs["plan"][0, :, 0] = x
        errors, rates = [], []
        prev = request = 0.
        for i in range(300):
          # Smooth 15-second curve with an intentionally 15% under-turning plan.
          a = sign * 1.5 * np.sin(np.pi * i / 299)**2
          k = a / speed**2
          for j, delta in ((1, -1.8), (2, 1.8)):
            lines[0, j, :, 0] = .5*k*x*x + delta
          inputs["plan"][0, :, 1] = .85*.5*k*x*x
          target = .85*k + helper.update(inputs, speed, True, .85*k, enabled)
          request = smooth_value(target, request, tau)
          for _ in range(5):
            limited, _ = clip_curvature(speed, prev, request, 0.)
            rates.append(abs(limited-prev)*speed**2/.01)
            prev = limited
          errors.append(abs(a-prev*speed**2))
        results.append(dict(speed_mps=speed, bend="left" if sign < 0 else "right", blendful=enabled, filter_seconds=tau,
                            mean_request_error_mps2=round(float(np.mean(errors)), 5),
                            p95_request_rate_mps3=round(float(np.percentile(rates, 95)), 5)))
  return results


if __name__ == "__main__":
  parser = argparse.ArgumentParser(description=__doc__)
  mode = parser.add_mutually_exclusive_group(required=True)
  mode.add_argument("--bench", action="store_true")
  mode.add_argument("--log", type=Path)
  args = parser.parse_args()
  print(json.dumps(bench() if args.bench else report(samples(records(args.log))), indent=2))
