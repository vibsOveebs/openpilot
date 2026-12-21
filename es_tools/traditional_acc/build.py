"""Build the offline Traditional ACC replay. Never authorizes a vehicle release."""
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).parent
CASES = {'traffic', 'release', 'bend', 'caution', 'cutin', 'interrupt', 'unknown'}


def load(path):
  results = {}
  for line in Path(path).read_text(encoding='utf-8').splitlines():
    if not line.startswith('TRACE '):
      continue
    record = json.loads(line[6:])
    case, mph = record['case'], record['mph']
    if case not in CASES or case in results:
      raise ValueError('Missing or duplicate case label')
    if record['dt'] != .05 or len(mph) != 441 or not all(math.isfinite(v) and v >= 0. for v in mph):
      raise ValueError('Expected 22 seconds of 20 Hz data')
    if abs(mph[0] - (70 if case == 'caution' else 80)) > .01:
      raise ValueError(f'Mismatched initial speed in {case}')
    results[case] = mph
  if results.keys() != CASES:
    raise ValueError('Incomplete replay')
  return results


def checks(trace, base):
  def falling(case, start, end):
    v = trace[case]
    return all(v[i+1] < v[i] for i in range(20*start, 20*end))

  def recovery_step(case, start):
    v = trace[case]
    i = start * 20
    before = (v[i] - v[i-1]) * .44704 / .05
    after = (v[i+1] - v[i]) * .44704 / .05
    return after - max(before, 0.)

  return {
    'slows_for_lead': trace['traffic'][120] < 78.,
    'matches_base_through_lead': trace['traffic'][:121] == base['traffic'][:121],
    'returns_after_lead_with_steady_prediction': abs(trace['traffic'][-1] - 80.) < .5,
    'returns_after_lead_with_positive_prediction': abs(trace['release'][-1] - 80.) < .5,
    'slows_for_cut_in': trace['cutin'][240] < trace['cutin'][80] - 2.,
    'matches_base_during_cut_in': trace['cutin'][:241] == base['cutin'][:241],
    'matches_base_during_bend': trace['bend'][:121] == base['bend'][:121] and trace['bend'][120] < 79.,
    'recovers_after_bend': abs(trace['bend'][-1] - 80.) < .5,
    'honors_slowdown_without_lead': falling('caution', 4, 9),
    'slows_when_interrupted': falling('interrupt', 9, 11),
    'back_to_target_after_interrupt': abs(trace['interrupt'][-1] - 80.) < .5,
    'no_clearance_matches_base': trace['unknown'] == base['unknown'],
    # 0.03 m/s² per frame with 0.002 allowance for 4-decimal mph serialization.
    'smooth_recovery_handoff': all(recovery_step(k, i) <= .032 for k, i in (
      ('traffic', 6), ('bend', 7), ('release', 6), ('cutin', 12), ('interrupt', 6), ('interrupt', 12), ('caution', 10))),
    'within_set_speed_tolerance': all(max(v) <= 80.5 for v in trace.values()),
  }


def main(target):
  data = [load(HERE / 'fixtures' / (k + '.txt')) for k in ('review', 'paired', 'legacy')]
  report = {name: checks(trace, data[0]) for name, trace in zip(('review','paired','legacy'), data, strict=True)}
  steady = [json.loads(line) for line in (HERE / 'fixtures/steady.jsonl').read_text().splitlines()]
  if sorted((x['target'], x['lead'], x['start_m']) for x in steady) != [(80,78,45),(80,78,65),(83,79,45),(83,79,65)]:
    raise ValueError('Incomplete following cases')
  steady.sort(key=lambda x: (x['lead'], -x['start_m']))
  report['following'] = [{k: float(v) for k, v in row.items() if k != 'mph'} for row in steady]
  report['paired']['matches_lead_last_five_seconds'] = all(x['last5_error'] < .5 for x in steady)
  report['vehicle_release'] = 'blocked - clearance scripted, no sensor or hardware validation'
  output = Path(target)
  template = (HERE / 'replay.html').read_text(encoding='utf-8')
  template = template.replace('__STEADY__', json.dumps(report['following'], allow_nan=False))
  output.write_text(template.replace('__TRACES__', json.dumps(data, allow_nan=False)), encoding='utf-8', newline='\n')
  output.with_suffix('.json').write_text(json.dumps(report, indent=2), encoding='utf-8', newline='\n')
  print(json.dumps(report['paired'], indent=2))
  if not all(report['paired'].values()):
    raise SystemExit(2)


if __name__ == '__main__':
  main(*sys.argv[1:])
