"""ES 1.0 counterpart to the offline DragonPilot reference. Synthetic inputs only."""
from contextlib import ExitStack
from pathlib import Path

from opendbc.car.toyota.interface import CarInterface
from opendbc.car.toyota.values import CAR
from openpilot.cereal import log
from openpilot.common.prefix import OpenpilotPrefix
from openpilot.common.realtime import DT_MDL
from openpilot.selfdrive.test.longitudinal_maneuvers.maneuver import Maneuver, Track, KalmanParams, LongitudinalPlanner


def test_planner():
  cp = CarInterface.get_non_essential_params(CAR.LEXUS_ES_TSS2)
  sp = CarInterface.get_non_essential_params_sp(cp, CAR.LEXUS_ES_TSS2)
  assert cp.openpilotLongitudinalControl
  sources = {v: k for k, v in log.LongitudinalPlan.LongitudinalPlanSource.schema.enumerants.items()}
  with OpenpilotPrefix(), ExitStack() as stack:
    radar = {k: stack.enter_context(log.RadarState.from_bytes(Path(k + '.bin').read_bytes()))
             for k in ('clear', 'leadOne', 'leadTwo')}
    for lead, source in [('leadOne', 'lead0'), ('leadTwo', 'lead1')]:
      planner = LongitudinalPlanner(cp, sp, init_v=25.)
      for key, expected in [('clear', 'e2e'), (lead, source), ('clear', 'e2e')]:
        m = Maneuver(key, duration=6., initial_speed=25., cruise_values=[30.]*2, lead_relevancy=key != 'clear',
                     initial_distance_lead=40., speed_lead_values=[20.]*2, personality=log.LongitudinalPersonality.standard)
        m.track = Track(0, 20., KalmanParams(DT_MDL))
        sm = m._make_messages(0)
        sm['radarState'] = radar[key]
        sm['modelV2'].action.desiredAcceleration = 0.
        sm['modelV2'].velocity.x = [25.]*33
        sm['modelV2'].orientationRate.z = [.0001]*33
        for i, model_lead in enumerate(sm['modelV2'].leadsV3):
          model_lead.prob = .98 if (key, i) in [('leadOne', 0), ('leadTwo', 1)] else 0.
        sm['carState'].vCruiseCluster = 108.
        sm['carState'].cruiseState.enabled = True
        sm['carControl'].enabled = True
        sm['selfdriveState'].enabled = True
        sm['gpsLocationExternal'] = sm['gpsLocation']
        for _ in range(80):
          planner.update(sm)
          assert planner.mpc.solution_status == 0
          assert abs(planner.output_v_target - 30.) < .01
        actual = sources[planner.mpc.source]
        print(key, actual, round(float(planner.output_a_target), 3), flush=True)
        assert actual == expected
        assert abs(planner.output_a_target) < .01 if key == 'clear' else planner.output_a_target < 0
    sm['controlsState'].forceDecel = True
    for _ in range(80):
      planner.update(sm)
      assert planner.mpc.solution_status == 0
    assert planner.output_a_target < 0
    print('PASS: forced deceleration on clear input.')


if __name__ == '__main__':
  test_planner()
