"""Set-speed priority against the stock 1.0 planner on the Lexus ES. Synthetic planner inputs only; no vehicle is involved.

Every speed is written in mph times MPH. The plant has no actuator lag unless the scene asks for it, so the
times below are those of the planner's command, not of a real car.
"""
import unittest
from functools import cache

import numpy as np
from openpilot.cereal import log
from openpilot.selfdrive.controls.lib import set_speed_priority as gate
from openpilot.selfdrive.controls.tests.set_speed_sim import Drive, Lead, drive

MPH = 0.44704  # m/s per mph
SET = 80.  # mph
STOCK, PRIORITY = False, True
RELAXED, STANDARD, AGGRESSIVE = (log.LongitudinalPersonality.relaxed, log.LongitudinalPersonality.standard,
                                 log.LongitudinalPersonality.aggressive)


def hold(t, v):
  return 0., 0.


def light(t, v):
  # braking toward the stop line, then held, then a launch once the light changes
  if t < 40.:
    return -1.2, 0.
  return (1.0 if v < 30. * MPH else 0.), 0.


def bend(t, v):
  # a curve the model plans at the lateral acceleration limit
  if 6. <= t < 14.:
    return -0.6, 2.8 / max(v, 1.)
  return 0., 0.


def prefers(target, gain):
  # a model that keeps pulling toward its own preferred speed
  def model(t, v):
    return float(np.clip(gain * (target * MPH - v), -2., 1.)), 0.
  return model


def eases(decel):
  # a model that asks for one gentle slowdown from 2 s to 8 s, then holds speed
  return lambda t, v: (decel if 2. <= t < 8. else 0., 0.)


def after_lead(t, v, then):
  # accelerating behind a 70 mph lead, then whatever the model asks once it leaves
  return (0.45, 0.) if t < 6. else (then, 0.)


SCENES = {
  'hold_under_set': Drive(30., 80. * MPH, 72. * MPH, model=hold),
  'hold_under_set_laggy': Drive(40., 80. * MPH, 72. * MPH, model=hold, lag=1.0),
  'relaxed_hold_under_set': Drive(30., 80. * MPH, 69. * MPH, model=hold, personality=RELAXED),
  'standard_hold_under_set': Drive(30., 80. * MPH, 69. * MPH, model=hold, personality=STANDARD),
  'aggressive_hold_under_set': Drive(30., 80. * MPH, 69. * MPH, model=hold, personality=AGGRESSIVE),
  'gentle_climb': Drive(45., 80. * MPH, 60. * MPH, model=lambda t, v: (0.1, 0.)),
  'lead_then_steady': Drive(45., 80. * MPH, 80. * MPH, model=lambda t, v: after_lead(t, v, 0.),
                            lead=Lead(65., 70. * MPH, end=6.)),
  'relaxed_lead_then_steady': Drive(45., 80. * MPH, 80. * MPH, model=lambda t, v: after_lead(t, v, 0.),
                                    lead=Lead(65., 70. * MPH, end=6.), personality=RELAXED),
  'lead_then_model_slow': Drive(50., 80. * MPH, 80. * MPH, model=lambda t, v: after_lead(t, v, -0.4 if t < 10. else 0.),
                                lead=Lead(65., 70. * MPH, end=6.)),
  'red_light': Drive(105., 80. * MPH, 80. * MPH, model=light),
  'curve': Drive(50., 80. * MPH, 80. * MPH, model=bend),
  'cut_in': Drive(40., 80. * MPH, 80. * MPH, lead=Lead(50., 55. * MPH, start=2., end=12.),
                  model=lambda t, v: (-2. if 2. <= t < 12. and v > 56. * MPH else 0., 0.)),
  'model_brake': Drive(45., 80. * MPH, 80. * MPH, model=lambda t, v: (-2. if 3. <= t < 6. else 0., 0.)),
  'forced_stop': Drive(20., 80. * MPH, 70. * MPH, model=lambda t, v: (0.45, 0.), force_decel=lambda t: t >= 2.),
  'insists_on_70': Drive(120., 80. * MPH, 80. * MPH, model=prefers(70., 0.25)),
  'prefers_75': Drive(45., 80. * MPH, 80. * MPH, model=prefers(75., 0.12)),
  'below_min_speed': Drive(12., 80. * MPH, 3. * MPH, model=hold),
  # gentle model slowdowns while already under the set speed: -0.35 m/s^2 loses 3.5 m/s over the plan and is kept, -0.2 is not
  'eases_under_set': Drive(45., 80. * MPH, 70. * MPH, model=eases(-0.35)),
  'drifts_under_set': Drive(45., 80. * MPH, 70. * MPH, model=eases(-0.2)),
}


@cache
def run(name, priority):
  return drive(SCENES[name], priority)


def episodes(a, threshold=0.3):
  # count of separate stretches where the acceleration exceeds the threshold
  on = np.asarray(a) > threshold
  return int(np.sum(on[1:] & ~on[:-1]) + int(on[0]))


class TestSetSpeedPriority(unittest.TestCase):
  def assertAtSet(self, name, t):
    result = run(name, PRIORITY)
    self.assertLess(abs(result.mph_at(t) - SET), 0.5, str(result))
    self.assertLess(result.mph.max(), SET + 0.5, str(result))

  def test_clear_road_reaches_the_set_speed_gently(self):
    self.assertLess(run('hold_under_set', STOCK).mph_at(25.), 77.)   # stock 1.0 stays near where the model holds
    self.assertLess(run('gentle_climb', STOCK).mph_at(20.), 70.)
    self.assertAtSet('hold_under_set', 18.)
    self.assertAtSet('gentle_climb', 30.)
    for name in ('hold_under_set', 'gentle_climb'):   # about 1 mph per second at most, no jump
      result = run(name, PRIORITY)
      self.assertLessEqual(result.a.max(), gate.A_EASE + 0.01, str(result))
      self.assertLess(result.max_step, 0.05, str(result))
    slow = run('hold_under_set', PRIORITY)
    self.assertGreater(slow.mph_at(6.), 73.)   # not a burst: still well short of 80 after five seconds
    self.assertLess(slow.mph_at(6.), 78.5)

  def test_reaches_the_set_speed_with_a_sluggish_car(self):
    result = run('hold_under_set_laggy', PRIORITY)
    self.assertLess(abs(result.mph_at(30.) - SET), 0.5, str(result))
    self.assertLess(result.mph.max(), SET + 0.5, str(result))

  def test_every_personality_reaches_the_set_speed(self):
    # 69 mph with 80 selected and the model content: stock Relaxed never arrives; the gentle climb does on every profile
    self.assertLess(run('relaxed_hold_under_set', STOCK).mph_at(29.), 72.)
    self.assertLess(run('standard_hold_under_set', STOCK).mph_at(29.), 74.)
    self.assertLess(run('aggressive_hold_under_set', STOCK).mph_at(29.), 78.)
    for name in ('relaxed_hold_under_set', 'standard_hold_under_set', 'aggressive_hold_under_set'):
      with self.subTest(name):
        result = run(name, PRIORITY)
        self.assertLess(abs(result.mph_at(16.) - SET), 0.5, str(result))
        self.assertLessEqual(result.a.max(), gate.A_EASE + 0.01, str(result))
        self.assertLess(result.max_step, 0.05, str(result))
    self.assertLess(abs(run('relaxed_lead_then_steady', PRIORITY).mph_at(32.) - SET), 0.5)

  def test_returns_after_a_lead(self):
    stock, new = run('lead_then_steady', STOCK), run('lead_then_steady', PRIORITY)
    for result in (stock, new):   # both slow for the lead
      self.assertLess(result.mph_at(6.), 76.)
    self.assertLess(stock.mph_at(32.), 76.)   # stock 1.0 does not come back
    self.assertLess(abs(new.mph_at(32.) - SET), 0.5, str(new))
    self.assertLess(new.max_step, 0.2, str(new))

  def test_model_slowdown_after_lead_is_kept(self):
    new = run('lead_then_model_slow', PRIORITY)
    self.assertLess(new.mph_at(10.), new.mph_at(6.) - 2.)   # the model's own slowdown still applies
    self.assertLess(abs(new.mph_at(42.) - SET), 0.5, str(new))

  def test_red_light(self):
    for mode in (STOCK, PRIORITY):
      result = run('red_light', mode)
      for t in (36., 39.):
        self.assertLess(result.mph_at(t), 1.)   # stopped and held by the model
      self.assertGreater(result.mph_at(45.), 10.)   # launched by the model
    self.assertLess(run('red_light', STOCK).mph_at(103.), 45.)   # stock stays near the model's speed
    self.assertLess(abs(run('red_light', PRIORITY).mph_at(103.) - SET), 0.5)

  def test_curve(self):
    for mode in (STOCK, PRIORITY):
      self.assertLess(run('curve', mode).mph_at(13.), 76.)   # both take the curve slowly
    self.assertLess(abs(run('curve', PRIORITY).mph_at(42.) - SET), 0.5)

  def test_cut_in_and_model_brake(self):
    for mode in (STOCK, PRIORITY):
      cut = run('cut_in', mode)
      self.assertGreater(cut.min_gap, 0.4, str(cut))   # never reaches the lead
      self.assertLess(cut.mph_at(13.), 60.)
      self.assertLess(run('model_brake', mode).mph_at(6.), 68.)   # a model stop request is honored at once
    new, stock = run('model_brake', PRIORITY), run('model_brake', STOCK)
    self.assertGreater(new.mph_at(10.), 64., str(new))   # no carried brake once the model stops braking
    self.assertGreater(new.mph_at(10.), stock.mph_at(10.) - 1.0)
    self.assertLess(abs(new.mph_at(35.) - SET), 0.5, str(new))

  def test_forced_stop_and_low_speed_stay_stock(self):
    forced = run('forced_stop', PRIORITY)
    self.assertGreater(forced.accel[forced.t < 2.][-1], 0.)
    self.assertLessEqual(forced.accel[forced.t >= 2.].max(), 0.)   # forced deceleration cancels the climb at once
    self.assertLess(forced.mph[-1], forced.mph_at(2.))
    for mode in (STOCK, PRIORITY):
      self.assertLess(run('below_min_speed', mode).mph[-1], 15.)   # the model owns creeps and launches

  def test_repeated_model_pushback_waits_longer(self):
    new = run('insists_on_70', PRIORITY)
    self.assertGreater(new.mph.min(), 60., str(new))
    self.assertLess(new.mph.max(), SET + 0.5, str(new))
    self.assertLess(new.mph.mean(), 76., str(new))   # the model's preference is respected between attempts
    self.assertLessEqual(episodes(new.accel), 7, str(new))   # and not fought constantly
    self.assertLess(abs(run('insists_on_70', STOCK).mph[-1] - 70.), 1.5)

  def test_mild_preference_is_ignored(self):
    self.assertLess(run('prefers_75', STOCK).mph[-1], 77.)
    new = run('prefers_75', PRIORITY)
    self.assertGreater(new.mph.min(), 79., str(new))

  def test_gentle_slowdown_under_the_set_speed(self):
    # -0.35 m/s^2 loses 3.5 m/s over the plan: kept, then the set speed returns once it is over
    stock, new = run('eases_under_set', STOCK), run('eases_under_set', PRIORITY)
    self.assertLess(stock.mph_at(8.), stock.mph_at(2.) - 4.)
    self.assertLess(new.mph_at(8.), new.mph_at(2.) - 3., str(new))
    self.assertLess(stock.mph_at(40.), 70.)
    self.assertLess(abs(new.mph_at(40.) - SET), 0.5, str(new))
    # -0.2 m/s^2 only loses 2 m/s over the plan: below the slowdown threshold, so the set speed wins
    new = run('drifts_under_set', PRIORITY)
    self.assertGreater(new.mph_at(8.), new.mph_at(2.) + 2., str(new))
    self.assertLess(abs(new.mph_at(40.) - SET), 0.5, str(new))


def report():
  print(f"{'scenario':26s} {'mode':8s} speed at 0/5/10/15/20/30/45/60/90/120 s | min max final | min gap | a max | sources | max step")
  for name in SCENES:
    for mode, label in ((STOCK, '1.0'), (PRIORITY, 'priority')):
      print(f"{name:26s} {label:8s} {run(name, mode)}")
  print("\nseconds to 79.5 mph from 69 mph with 80 selected, model content, no lead")
  for name, label in (('relaxed_hold_under_set', 'Relaxed'), ('standard_hold_under_set', 'Standard'), ('aggressive_hold_under_set', 'Aggressive')):
    print(f"  {label:10s} stock 1.0: {run(name, STOCK).seconds_to(79.5)}   set-speed priority: {run(name, PRIORITY).seconds_to(79.5)}")


if __name__ == '__main__':
  report()
