import tempfile
import unittest
from pathlib import Path

import zstandard
from openpilot.cereal import log
from es_tools.bends import records
from es_tools.speed_report import summarize


def cycle(t=1_000_000_000, source='e2e', selector='cruise', target=80, cruise=80):
  def new(name, dt):
    event = log.Event.new_message(valid=True, logMonoTime=t+dt)
    event.init(name)
    return event

  cs = new('carState', -8_000_000)
  cs.carState.canValid = True
  cs.carState.vEgo = 70 * .44704
  cs.carState.vCruiseCluster = 80 * 1.609344
  cs.carState.vCruise = cruise * 1.609344
  cc = new('carControl', -7_000_000)
  cc.carControl.longActive = True
  ctl = new('controlsState', -6_000_000)
  plan = new('longitudinalPlan', 0)
  plan.longitudinalPlan.longitudinalPlanSource = source
  sp = new('longitudinalPlanSP', 1_000_000)
  sp.longitudinalPlanSP.longitudinalPlanSource = selector
  sp.longitudinalPlanSP.vTarget = target * .44704
  return [cs, cc, ctl, plan, sp]


class TestSpeedReport(unittest.TestCase):
  def test_speed_filter(self):
    self.assertEqual(summarize(cycle(), set_mph=80, actual_mph=70)['matches'], 1)
    self.assertEqual(summarize(cycle(), set_mph=60)['matches'], 0)
    self.assertEqual(summarize(cycle(), actual_mph=55)['matches'], 0)

  def test_stream(self):
    with tempfile.TemporaryDirectory() as tmp:
      path = Path(tmp) / 'rlog.zst'
      events = [e for i in range(1200) for e in cycle(1_000_000_000 + i * 50_000_000)]
      path.write_bytes(zstandard.compress(b''.join(e.to_bytes() for e in events)))
      result = summarize(records(path))
    self.assertEqual(result['matches'], 1200)
    self.assertEqual(result['matched_sources'], [dict(target='cruise', acceleration='e2e', frames=1200)])

  def test_sources(self):
    for selector in ('sccVision', 'sccMap', 'speedLimitAssist'):
      events = cycle(source='lead0', selector=selector, target=70)
      events[4].longitudinalPlanSP.speedLimit.assist.active = selector == 'speedLimitAssist'
      events[2].controlsState.forceDecel = True
      result = summarize(events[::-1])
      self.assertEqual(result['matched_sources'], [dict(target=selector, acceleration='lead0', frames=1)])
      self.assertEqual(result['frames']['selected_target_below_input'], 1)
      self.assertEqual(result['frames']['force_decel'], 1)
      self.assertEqual(result['frames'].get('speed_limit_assist_active', 0), int(selector == 'speedLimitAssist'))

  def test_display_mismatch(self):
    events = cycle(cruise=70, target=70)
    events[0].carState.vEgo = 66 * .44704
    events[0].carState.vEgoCluster = 70 * .44704
    frames = summarize(events, actual_mph=70)['frames']
    self.assertEqual(frames['cruise_input_below_display'], 1)
    self.assertNotIn('selected_target_below_input', frames)

  def test_missing_or_invalid(self):
    for i in range(5):
      events = cycle()
      self.assertEqual(summarize(events[:i]+events[i+1:])['matches'], 0)
      events[i].valid = False
      self.assertEqual(summarize(events)['matches'], 0)
    events = cycle()
    events[0].logMonoTime = 1
    self.assertEqual(summarize(events)['matches'], 0)
    self.assertEqual(summarize(cycle() + cycle(1_050_000_000)[:-1])['matches'], 1)

  def test_exclusions(self):
    for name, field, value in [('carState', 'vCruise', 255.), ('carState', 'vCruiseCluster', float('nan')),
                               ('carState', 'canValid', False), ('carState', 'vEgo', 79 * .44704),
                               ('carControl', 'longActive', False)]:
      events = cycle()
      event = next(e for e in events if e.which() == name)
      setattr(getattr(event, name), field, value)
      self.assertEqual(summarize(events)['matches'], 0)
