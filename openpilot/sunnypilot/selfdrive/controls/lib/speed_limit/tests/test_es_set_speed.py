"""Run the ES cruise selector with real resolver and synthetic map and vehicle data."""
import time
from types import SimpleNamespace as Obj

from opendbc.car.car_helpers import interfaces
from opendbc.car.toyota.values import CAR
from openpilot.common.constants import CV
from openpilot.common.gps import get_gps_location_service
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.car.cruise import V_CRUISE_UNSET
from openpilot.sunnypilot.selfdrive.controls.lib.longitudinal_planner import LongitudinalPlannerSP, LongitudinalPlanSource
from openpilot.sunnypilot.selfdrive.controls.lib.speed_limit.common import Mode, Policy


class TestEsSetSpeed(OpenpilotTestCase):
  def setup_method(self):
    self.params = Params()
    model = CAR.LEXUS_ES_TSS2
    ci = interfaces[model]
    self.cp = ci.get_non_essential_params(model)
    self.extra = ci.get_non_essential_params_sp(self.cp, model)
    self.assertTrue(self.cp.openpilotLongitudinalControl)
    self.assertTrue(self.cp.pcmCruise)

  def test_saved_assist_and_changing_limits(self):
    for metric in (False, True):
      self.params.put_bool("IsMetric", metric, block=True)
      for policy in (Policy.map_data_only, Policy.car_state_only):
        self.params.put("SpeedLimitPolicy", int(policy), block=True)
        self.params.put("SpeedLimitMode", int(Mode.assist), block=True)
        planner = LongitudinalPlannerSP(self.cp, self.extra, None)
        gps = Obj(unixTimestampMillis=time.monotonic() * 1000, latitude=33., longitude=-117.)
        sm = {
          'carControl': Obj(enabled=True, cruiseControl=Obj(override=False)),
          'controlsState': Obj(curvature=0.),
          'modelV2': Obj(orientationRate=Obj(z=[0.001] * 33), velocity=Obj(x=[24.] * 33)),
          'liveMapDataSP': Obj(speedLimitAheadValid=False, speedLimitAheadDistance=0.),
          'carStateSP': Obj(),
          get_gps_location_service(self.params): gps,
        }
        for i, (driver_mph, limit_mph) in enumerate(((55, 35), (55, 65), (50, 25), (50, 0), (45, 60), (55, 30))):
          if i == 1:  # a stale preference restored after startup
            self.params.put("SpeedLimitMode", int(Mode.assist), block=True)
          target = driver_mph * CV.MPH_TO_MS
          limit = limit_mph * CV.MPH_TO_MS
          sm['carState'] = Obj(vCruiseCluster=target * CV.MS_TO_KPH)
          sm['liveMapDataSP'].speedLimit = limit if policy == Policy.map_data_only else 0.
          sm['liveMapDataSP'].speedLimitValid = sm['liveMapDataSP'].speedLimit > 0.
          sm['carStateSP'].speedLimit = limit if policy == Policy.car_state_only else 0.
          for _ in range(60):
            selected, _ = planner.update_targets(sm, 24., 0., target)
            self.assertAlmostEqual(planner.resolver.speed_limit, limit)
            self.assertAlmostEqual(selected, target)
            self.assertEqual(planner.source, LongitudinalPlanSource.cruise)
            self.assertEqual(planner.sla.output_v_target, V_CRUISE_UNSET)
            self.assertFalse(planner.sla.enabled)
          self.assertEqual(self.params.get("SpeedLimitMode"), Mode.warning)

  def test_preserve_advisory_preferences(self):
    for mode in (Mode.off, Mode.information, Mode.warning):
      self.params.put("SpeedLimitMode", int(mode), block=True)
      planner = LongitudinalPlannerSP(self.cp, self.extra, None)
      self.assertFalse(planner.sla.enabled)
      self.assertEqual(self.params.get("SpeedLimitMode"), mode)

  def test_off_ignores_sources_and_clears_last_limit(self):
    self.params.put("SpeedLimitMode", int(Mode.information), block=True)
    self.params.put("SpeedLimitPolicy", int(Policy.car_state_only), block=True)
    planner = LongitudinalPlannerSP(self.cp, self.extra, None)
    resolver = planner.resolver
    sm = {'carStateSP': Obj(speedLimit=20.), 'liveMapDataSP': Obj(speedLimitValid=False, speedLimitAheadValid=False,
                                                                speedLimitAheadDistance=0.),
          get_gps_location_service(self.params): Obj(unixTimestampMillis=time.monotonic()*1000)}
    resolver.update(24., sm)
    self.assertTrue(resolver.speed_limit_last_valid)
    self.params.put("SpeedLimitMode", int(Mode.off), block=True)
    for _ in range(120):
      resolver.update(24., sm)
    resolver.update(24., {})  # Off must not query either source.
    self.assertFalse(resolver.speed_limit_valid or resolver.speed_limit_last_valid)
    self.assertEqual((resolver.speed_limit_final_last, resolver.speed_limit_offset, resolver.distance), (0., 0., 0.))
    self.assertFalse(any(resolver.limit_solutions.values()))
    self.params.put("SpeedLimitMode", int(Mode.information), block=True)
    sm['carStateSP'].speedLimit = 15.
    for _ in range(120):
      resolver.update(24., sm)
    self.assertEqual(resolver.speed_limit_last, 15.)
