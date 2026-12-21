"""Offline reference test only. No vehicle connection, message publisher or actuator output."""
from contextlib import ExitStack
from pathlib import Path

from cereal import log
from opendbc.car.toyota.interface import CarInterface
from opendbc.car.toyota.values import CAR
from openpilot.selfdrive.controls.lib.longitudinal_planner import LongitudinalPlanner


class Inputs(dict):
  valid = {'maaControl': False}


def test_planner():
  cp = CarInterface.get_non_essential_params(CAR.LEXUS_ES_TSS2)
  assert cp.openpilotLongitudinalControl
  sm = Inputs()
  for name in ('carState', 'controlsState', 'carControl', 'selfdriveState', 'modelV2', 'liveParameters', 'maaControl'):
    sm[name] = log.Event.new_message().init(name)
  sm['controlsState'].longControlState = 'pid'
  sm['selfdriveState'].enabled = True
  sm['selfdriveState'].personality = 'standard'
  sm['carState'].vEgo = 25.
  sm['carState'].vCruise = 108.
  sm['modelV2'].action.desiredAcceleration = 0.
  with ExitStack() as stack:
    radar = {k: stack.enter_context(log.RadarState.from_bytes(Path(k + '.bin').read_bytes()))
             for k in ('clear', 'leadOne', 'leadTwo')}
    for key, state in radar.items():
      for name in ('leadOne', 'leadTwo'):
        lead = getattr(state, name)
        assert lead.status == (key == name)
        if lead.status:
          assert (lead.dRel, lead.vLead, lead.vRel) == (40., 20., -5.)
    print('PASS: both lead flags, relative speed, speed and range survived serialization.')
    for lead, source in [('leadOne', 'lead0'), ('leadTwo', 'lead1')]:
      planner = LongitudinalPlanner(cp, init_v=25.)
      for key, expected in [('clear', 'cruise'), (lead, source), ('clear', 'cruise')]:
        sm['radarState'] = radar[key]
        for _ in range(80):
          planner.update(sm)
          assert planner.mpc.solution_status == 0
        print(key, planner.mpc.source, round(float(planner.output_a_target), 3))
        assert planner.mpc.source == expected
        assert planner.output_a_target > 0 if key == 'clear' else planner.output_a_target < 0
    sm['controlsState'].forceDecel = True
    for _ in range(80):
      planner.update(sm)
      assert planner.mpc.solution_status == 0
    assert planner.output_a_target < 0
    print('PASS: forced deceleration on clear input.')


if __name__ == '__main__':
  test_planner()
