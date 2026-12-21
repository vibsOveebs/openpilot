"""Set-speed priority gate and gentle climb with scripted inputs. Pure logic; no planner, sensor or vehicle is involved."""
import unittest
from itertools import pairwise

from openpilot.common.realtime import DT_MDL
from openpilot.selfdrive.controls.lib import set_speed_priority as gate
from openpilot.selfdrive.controls.lib.set_speed_priority import CruiseEase, SetSpeedPriority

CRUISE = 30.  # m/s


def plan(v, drop=0.):
  # a plan that starts at v and falls linearly by drop m/s over its horizon
  return [v - drop * i / 32 for i in range(33)]


def frames(seconds):
  return int(round(seconds / DT_MDL))


class TestSetSpeedPriority(unittest.TestCase):
  def setUp(self):
    self.gate = SetSpeedPriority(dt=DT_MDL)

  def feed(self, count, **inputs):  # not named run: TestCase.run is the unittest entry point
    args = {'v_ego': CRUISE, 'lead': False, 'curve': False, 'stop': False, 'model_a': 0., 'plan_v': plan(CRUISE), **inputs}
    return [self.gate.update(**args) for _ in range(count)]

  def settle(self):
    # a clear road with no recent slowdown: the set speed is in charge
    self.assertEqual(self.feed(10)[-1], True)
    self.assertTrue(self.gate.active)

  def test_clear_road_takes_the_set_speed_after_half_a_second(self):
    self.assertEqual(self.feed(12), [False] * 9 + [True] * 3)

  def test_lead_curve_and_stop_block_the_set_speed(self):
    for blocked in ({'lead': True}, {'curve': True}):
      with self.subTest(blocked):
        self.setUp()
        self.settle()
        self.assertFalse(any(self.feed(40, **blocked)))
        self.assertEqual(self.feed(10)[-1], True)   # back half a second after it clears
    self.setUp()
    self.settle()
    self.assertFalse(any(self.feed(40, stop=True)))
    out = self.feed(self.gate.hold_needed, stop=False)
    self.assertFalse(any(out[:-1]))   # a stop is a slowdown too: the set speed waits for the whole hold
    self.assertTrue(out[-1])

  def test_braking_and_a_falling_plan_yield_at_once_then_hold(self):
    for slowing in ({'model_a': gate.A_BRAKE}, {'plan_v': plan(CRUISE, gate.V_PLAN_DROP)}, {'plan_v': []}):
      with self.subTest(slowing):
        self.setUp()
        self.settle()
        self.assertFalse(self.feed(1, **slowing)[0])
        self.assertEqual(self.gate.hold_needed, frames(2 * gate.HOLD_TIME))   # it came right after the set speed resumed
        out = self.feed(self.gate.hold_needed)
        self.assertFalse(any(out[:-1]))   # the model slowdown must be over for the whole hold
        self.assertTrue(out[-1])

  def test_mild_requests_do_not_count_as_slowing(self):
    self.settle()
    self.assertTrue(self.feed(40, model_a=gate.A_BRAKE + 0.05, plan_v=plan(CRUISE, gate.V_PLAN_DROP - 0.05))[-1])

  def test_low_speed_stays_with_the_model(self):
    self.assertFalse(any(self.feed(40, v_ego=gate.V_MIN - 0.1)))
    self.assertEqual(self.feed(10, v_ego=gate.V_MIN + 0.1)[-1], True)

  def test_repeated_pushback_lengthens_the_hold(self):
    needed = []
    self.settle()
    for _ in range(7):
      self.assertFalse(self.feed(1, model_a=-1.)[0])   # the model slows the car again within the rejection window
      needed.append(self.gate.hold_needed)
      self.assertFalse(self.feed(needed[-1] - 1)[-1])
      self.assertTrue(self.feed(1)[-1])
    self.assertEqual(needed, [frames(min(gate.HOLD_TIME * 2 ** i, gate.HOLD_MAX)) for i in range(1, 8)])

  def test_slowdown_after_the_rejection_window_does_not_lengthen_the_hold(self):
    self.settle()
    self.feed(frames(gate.REJECT_TIME))
    self.assertFalse(self.feed(1, model_a=-1.)[0])
    self.assertEqual(self.gate.hold_needed, frames(gate.HOLD_TIME))

  def test_trusted_set_speed_restores_the_short_hold(self):
    self.settle()
    self.assertFalse(self.feed(1, model_a=-1.)[0])
    self.assertEqual(self.gate.hold_needed, frames(gate.HOLD_TIME * 2))
    self.assertTrue(self.feed(frames(gate.HOLD_TIME * 2) + frames(gate.TRUST_TIME))[-1])
    self.assertEqual(self.gate.hold_needed, frames(gate.HOLD_TIME))

  def test_disabled_and_reset(self):
    self.settle()
    self.gate.enabled = False
    self.assertFalse(any(self.feed(20)))
    self.gate.enabled = True
    self.assertEqual(self.feed(10)[-1], True)
    self.settle()
    self.gate.reset()
    self.assertFalse(self.gate.active)


class TestCruiseEase(unittest.TestCase):
  def setUp(self):
    self.ease = CruiseEase(dt=DT_MDL)

  def test_ramps_to_the_cap_and_eases_into_the_set_speed(self):
    out = [self.ease.update(10.) for _ in range(frames(10.))]   # ten seconds under the set speed
    self.assertEqual(out[0], gate.J_EASE * DT_MDL)   # eased in, not a jump
    self.assertLessEqual(max(out), gate.A_EASE)
    self.assertAlmostEqual(out[-1], gate.A_EASE)
    self.assertLess(max(abs(b - a) for a, b in pairwise(out)), gate.J_EASE * DT_MDL + 1e-9)

    near = [self.ease.update(0.2) for _ in range(frames(10.))]   # within the proportional band
    self.assertGreater(near[-1], 0.)   # still climbing
    self.assertLessEqual(near[-1], gate.V_EASE_GAIN * 0.2 + 1e-9)   # but eased off toward the set speed
    over = [self.ease.update(-2.) for _ in range(frames(10.))]   # over the set speed comes back down
    self.assertAlmostEqual(over[-1], -gate.A_EASE)

  def test_track_starts_the_climb_from_the_last_acceleration(self):
    for _ in range(frames(10.)):
      self.ease.update(10.)
    self.assertAlmostEqual(self.ease.a, gate.A_EASE)
    self.ease.track(0.2)
    self.assertAlmostEqual(self.ease.a, 0.2)   # pulled down to the last acceleration
    self.ease.track(0.8)
    self.assertAlmostEqual(self.ease.a, 0.2)   # never pushed up
    self.assertAlmostEqual(self.ease.update(10.), 0.2 + gate.J_EASE * DT_MDL)

  def test_track_never_carries_a_brake(self):
    for _ in range(frames(10.)):
      self.ease.update(-2.)
    self.assertAlmostEqual(self.ease.a, -gate.A_EASE)
    self.ease.track(-1.5)
    self.assertEqual(self.ease.a, 0.)
    self.assertEqual(self.ease.update(10.), gate.J_EASE * DT_MDL)

  def test_reset(self):
    self.ease.update(10.)
    self.ease.reset()
    self.assertEqual(self.ease.a, 0.)


if __name__ == '__main__':
  unittest.main()
