"""Offline ES cruise discrepancy report. Only aggregated counts leave the reader."""
import argparse
from collections import Counter, deque
import json
from math import isfinite
from pathlib import Path


def summarize(events, *, set_mph=None, actual_mph=None):
  counts = Counter()
  sources = Counter()
  cluster_seen = False
  # The planner publishes the two plan messages consecutively at 20 Hz.
  # Allow logging across sockets to reorder them, but never pair adjacent cycles.
  history = {k: deque(maxlen=100) for k in ('carState', 'carControl', 'controlsState', 'longitudinalPlanSP')}
  pending = deque()

  def sample(t, source):
    inputs = {}
    for name, rows in history.items():
      if name == 'longitudinalPlanSP':
        item = min((r for r in rows if abs(r[0]-t) <= 20_000_000), key=lambda r: abs(r[0]-t), default=None)
      else:
        item = max((r for r in rows if 0 <= t-r[0] <= 150_000_000), key=lambda r: r[0], default=None)
      if item is None or item[1] is None:
        counts['missing_stale_or_invalid'] += 1
        return
      inputs[name] = item[1]

    if not inputs['carControl']:
      counts['inactive'] += 1
      return
    actual, displayed, cruise = inputs['carState']
    target, selector, assist = inputs['longitudinalPlanSP']
    if not (all(map(isfinite, (actual, displayed, cruise, target))) and actual >= 0 and target >= 0
            and 0 < displayed < 255 and 0 < cruise < 255):
      counts['unset_or_bad_speed'] += 1
      return
    # CarState cruise fields are km/h. Cluster speed and the SP target are m/s.
    actual /= 0.44704
    target /= 0.44704
    displayed /= 1.609344
    cruise /= 1.609344
    counts['active'] += 1
    if displayed - actual < 5:
      return
    counts['gap_at_least_5_mph'] += 1
    if set_mph is not None and abs(displayed - set_mph) > 1:
      return
    if actual_mph is not None and abs(actual - actual_mph) > 2:
      return
    counts['matched'] += 1
    sources[(selector, source)] += 1
    if cruise < displayed - 2:
      counts['cruise_input_below_display'] += 1
    if target < cruise - 2:
      counts['selected_target_below_input'] += 1
    if inputs['controlsState']:
      counts['force_decel'] += 1
    if assist:
      counts['speed_limit_assist_active'] += 1

  for event in events:
    name = event.which()
    if name not in history and name != 'longitudinalPlan':
      continue
    t = event.logMonoTime
    while pending and (t - pending[0][0] > 200_000_000 or len(pending) >= 32):
      sample(*pending.popleft())
    if name == 'longitudinalPlan':
      if event.valid:
        pending.append((t, str(event.longitudinalPlan.longitudinalPlanSource)))
      else:
        counts['invalid_plan'] += 1
      continue
    value = None
    if event.valid:
      x = getattr(event, name)
      if name == 'carState' and x.canValid:
        cluster_seen = cluster_seen or x.vEgoCluster != 0.
        value = (x.vEgoCluster if cluster_seen else x.vEgo, x.vCruiseCluster, x.vCruise)
      elif name == 'carControl':
        value = x.longActive
      elif name == 'controlsState':
        value = x.forceDecel
      elif name == 'longitudinalPlanSP':
        value = (x.vTarget, str(x.longitudinalPlanSource), x.speedLimit.assist.active)
    history[name].append((t, value))
  while pending:
    sample(*pending.popleft())
  return {'frames': dict(counts), 'matches': counts['matched'],
          'matched_sources': [{'target': a, 'acceleration': b, 'frames': n} for (a, b), n in sorted(sources.items())]}


if __name__ == '__main__':
  from es_tools.bends import records
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('log', type=Path)
  parser.add_argument('--set-mph', type=int, help='Filter on displayed set speed within 1 mph')
  parser.add_argument('--actual-mph', type=int, help='Filter on displayed vehicle speed within 2 mph')
  args = parser.parse_args()
  print(json.dumps(summarize(records(args.log), set_mph=args.set_mph, actual_mph=args.actual_mph), indent=2))
