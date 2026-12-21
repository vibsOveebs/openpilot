"""Offline ES cruise regression. Synthetic model paths, without a vehicle or actuator messages."""
import time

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
from openpilot.sunnypilot.selfdrive.controls.lib.speed_limit.common import Mode, OffsetType, Policy


def run(params, case, limit):
  cp = CarInterface.get_non_essential_params(CAR.LEXUS_ES_TSS2)
  sp = CarInterface.get_non_essential_params_sp(cp, CAR.LEXUS_ES_TSS2)
  assert cp.openpilotLongitudinalControl
  params.put('SpeedLimitMode', int(Mode.assist), block=True)
  mph = CV.MPH_TO_MS
  m = Maneuver(case, duration=6., initial_speed=70*mph, cruise_values=[80*mph]*2,
               lead_relevancy=case == 'traffic', initial_distance_lead=46., speed_lead_values=[60*mph]*2,
               personality=log.LongitudinalPersonality.standard)
  m.track = Track(0, 60*mph, KalmanParams(DT_MDL))
  m.planner = LongitudinalPlanner(cp, sp, init_v=70*mph)
  original = m._make_messages
  t = np.asarray(ModelConstants.T_IDXS)
  def inputs(i):
    sm = original(i)
    cs = sm['carState']
    cs.vCruiseCluster = cs.vCruise
    cs.cruiseState.enabled = True
    sm['carControl'].enabled = True
    sm['selfdriveState'].enabled = True
    sm['liveMapDataSP'].speedLimitValid = True
    sm['liveMapDataSP'].speedLimit = limit*mph
    sm['gpsLocation'].unixTimestampMillis = int(1000*time.monotonic())
    sm['gpsLocationExternal'] = sm['gpsLocation']
    model = sm['modelV2']
    a = {'flat': 0., 'curve': 0., 'slowing': -.4, 'stop': -2.}.get(case, .45)
    model.action.desiredAcceleration = a
    model.action.shouldStop = case == 'stop'
    model.position.t = t.tolist()
    model.position.x = (cs.vEgo*t + .5*a*t*t).tolist()
    model.velocity.x = (cs.vEgo + a*t).tolist()
    model.acceleration.x = [a]*len(t)
    model.orientationRate.z = [.13 if case == 'curve' else 0.]*len(t)
    return sm
  m._make_messages = inputs
  for i in range(len(m.t)-1):
    m._step(i)
    assert m.planner.mpc.solution_status == 0
    assert abs(m.planner.output_v_target/mph-80.) < .01
    assert abs(m.planner.resolver.speed_limit_final/mph - (limit + 5)) < .01
    assert not m.planner.sla.enabled
    if case == 'stop':
      assert m.planner.output_should_stop
  print(case, 'sign', limit, 'advisory', limit+5, 'target 80', 'speed after 6 s', round(m.v_ego[-1]/mph, 3), flush=True)
  return m.v_ego/mph


def test_sign_and_path():
  with OpenpilotPrefix():
    p = Params()
    p.put_bool('IsMetric', False, block=True)
    p.put('SpeedLimitPolicy', int(Policy.map_data_only), block=True)
    p.put('SpeedLimitOffsetType', int(OffsetType.fixed), block=True)
    p.put('SpeedLimitValueOffset', 5, block=True)
    for case in ('open', 'flat', 'curve', 'slowing', 'stop', 'traffic'):
      low = run(p, case, 55)
      high = run(p, case, 65)
      np.testing.assert_allclose(low, high, atol=1e-6, rtol=0.)
      if case in ('open', 'flat'):
        assert low[-1] > 70.
      else:
        assert low[-1] < 70.


if __name__ == '__main__':
  test_sign_and_path()
  print('PASS')
