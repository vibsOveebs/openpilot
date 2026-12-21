"""ES TSS2 closed-loop regression using synthetic planner inputs, no vehicle I/O."""
import numpy as np

from opendbc.car.toyota.interface import CarInterface
from opendbc.car.toyota.values import CAR
from openpilot.cereal import log
from openpilot.common.constants import CV
from openpilot.common.params import Params
from openpilot.common.prefix import OpenpilotPrefix
from openpilot.common.realtime import DT_MDL
from openpilot.selfdrive.modeld.constants import ModelConstants
from openpilot.selfdrive.test.longitudinal_maneuvers.maneuver import Maneuver, Track, KalmanParams, LongitudinalPlanner

MPH = CV.MPH_TO_MS
CLEAR_AT = 6.
SET = 80.


def simulate(obstacle, after):
  cp = CarInterface.get_non_essential_params(CAR.LEXUS_ES_TSS2)
  sp = CarInterface.get_non_essential_params_sp(cp, CAR.LEXUS_ES_TSS2)
  assert cp.openpilotLongitudinalControl
  lead = obstacle == 'traffic'
  m = Maneuver(obstacle, duration=22., initial_speed=SET*MPH, cruise_values=[SET*MPH]*2,
               initial_distance_lead=65., speed_lead_values=[70*MPH]*2, lead_relevancy=lead,
               personality=log.LongitudinalPersonality.standard)
  m.track = Track(0, 70*MPH, KalmanParams(DT_MDL))
  m.planner = LongitudinalPlanner(cp, sp, init_v=SET*MPH)
  original = m._make_messages
  t = np.asarray(ModelConstants.T_IDXS)
  clear = round(CLEAR_AT / DT_MDL)

  def inputs(i):
    blocked = i < clear
    m.lead_relevancy = m.lead_present[i] = lead and blocked
    sm = original(i)
    cs = sm['carState']
    cs.vCruiseCluster = cs.vCruise
    cs.cruiseState.enabled = True
    sm['carControl'].enabled = True
    sm['carControl'].longActive = True
    sm['selfdriveState'].enabled = True
    sm['gpsLocationExternal'] = sm['gpsLocation']
    model = sm['modelV2']
    a = (0. if not lead else .45) if blocked else {'clear': .45, 'steady': 0., 'slow': -.4}[after]
    model.action.desiredAcceleration = a
    model.position.t = t.tolist()
    model.position.x = (cs.vEgo*t + .5*a*t*t).tolist()
    model.velocity.x = (cs.vEgo + a*t).tolist()
    model.acceleration.x = [a]*len(t)
    model.orientationRate.z = [.13 if blocked and not lead else 0.]*len(t)
    return sm

  m._make_messages = inputs
  for i in range(len(m.t)-1):
    m._step(i)
    assert m.planner.mpc.solution_status == 0
    assert abs(m.planner.output_v_target/MPH - SET) < .01
  speed = m.v_ego / MPH
  print(obstacle, after, 'start, 6, 12, 18, 22 s', np.round(speed[[0, clear, 2*clear, 3*clear, -1]], 2), 'max', round(max(speed), 2), flush=True)
  return speed[clear:]


def test_recovery():
  with OpenpilotPrefix():
    p = Params()
    p.put_bool('SmartCruiseControlVision', False, block=True)
    p.put_bool('SmartCruiseControlMap', False, block=True)
    for obstacle in ('traffic', 'curve'):
      for after in ('clear', 'steady', 'slow'):
        speed = simulate(obstacle, after)
        assert speed[0] < SET - 3
        assert max(speed) < SET + .5
        if after == 'clear':
          assert abs(speed[-1] - SET) < .5
        elif after == 'slow':
          assert speed[-1] < speed[0]
        else:
          assert speed[-1] < SET - 1


if __name__ == '__main__':
  test_recovery()
  print('PASS')
