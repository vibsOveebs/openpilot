"""Closed-loop runs of the Lexus ES planner against a scripted driving model.

Planner inputs are synthetic: no recording, sensor or vehicle is involved. The plant follows the
planner's acceleration with an optional first-order lag, so results show planner decisions, not real braking distances.
"""
from collections.abc import Callable

import numpy as np

from opendbc.car.structs import car
from opendbc.car.toyota.interface import CarInterface
from opendbc.car.toyota.values import CAR
from openpilot.cereal import custom, log
from openpilot.common.constants import CV
from openpilot.common.params import Params
from openpilot.common.prefix import OpenpilotPrefix
from openpilot.common.realtime import DT_MDL
from openpilot.selfdrive.controls.lib.longcontrol import LongCtrlState
from openpilot.selfdrive.controls.lib.longitudinal_planner import LongitudinalPlanner
from openpilot.selfdrive.controls.radard import RADAR_TO_CAMERA, KalmanParams, Track
from openpilot.selfdrive.modeld.constants import ModelConstants
from openpilot.sunnypilot.system.es_cruise import set_set_speed_priority

MPH = CV.MPH_TO_MS
T_PLAN = np.asarray(ModelConstants.T_IDXS)
LEAD_T = np.asarray(ModelConstants.LEAD_T_IDXS)
SOURCES = {v: k for k, v in log.LongitudinalPlan.LongitudinalPlanSource.schema.enumerants.items()}


class Lead:
  """A lead that appears a set distance ahead at start and then drives at a constant speed until end."""

  def __init__(self, distance: float, speed: float, start: float = 0., end: float | None = None):
    self.distance, self.speed, self.start, self.end = distance, speed, start, end
    self.x = 0.

  def active(self, t: float) -> bool:
    return self.start <= t and (self.end is None or t < self.end)


class Drive:
  """A scripted drive. model(t, v) returns the driving model's acceleration request and yaw rate.
  Speeds are in m/s, times in seconds. lag is the plant's first-order response time to the planner's acceleration."""

  def __init__(self, duration: float, set_speed: float, start_speed: float, model: Callable | None = None,
               lead: Lead | None = None, force_decel: Callable | None = None, lag: float = 0.0,
               personality=log.LongitudinalPersonality.standard):
    assert 0. <= set_speed <= 45. and 0. <= start_speed <= 45., "speeds are in m/s"
    self.duration = duration
    self.set_speed = set_speed
    self.start_speed = start_speed
    self.model = model
    self.lead = lead
    self.force_decel = force_decel
    self.lag = lag
    self.personality = personality


class Result:
  def __init__(self, t, v, a, source, gap):
    self.t, self.v, self.a, self.gap = np.asarray(t), np.asarray(v), np.asarray(a), np.asarray(gap)
    self.source = np.asarray(source)
    self.mph = self.v / MPH
    self.accel = self.a
    self.max_step = float(np.max(np.abs(np.diff(self.a)))) if len(self.a) > 1 else 0.
    self.min_gap = float(np.nanmin(self.gap)) if np.any(np.isfinite(self.gap)) else None

  def mph_at(self, t):
    return float(self.mph[np.searchsorted(self.t, t)])

  def seconds_to(self, mph):
    reached = np.flatnonzero(self.mph >= mph)
    return float(self.t[reached[0]]) if len(reached) else None

  def source_share(self, name):
    return float(np.mean(self.source == name))

  def __str__(self):
    marks = [t for t in (0, 5, 10, 15, 20, 30, 45, 60, 90, 120) if t <= self.t[-1] + 1e-6]
    speed = " ".join(f"{t:g}s:{self.mph_at(t):5.1f}" for t in marks)
    gap = "   n/a" if self.min_gap is None else f"{self.min_gap:6.1f}"
    return (f"{speed} | min {self.mph.min():5.1f} max {self.mph.max():5.1f} final {self.mph[-1]:5.1f} | min gap {gap} | " +
            f"a max {self.a.max():+.2f} | cruise {self.source_share('cruise'):.2f} e2e {self.source_share('e2e'):.2f} " +
            f"lead {self.source_share('lead0') + self.source_share('lead1'):.2f} | step {self.max_step:.2f}")


def drive(scene: Drive, priority: bool | None = None) -> Result:
  """Run the planner against the scene. priority=None keeps the default setting; True or False forces it."""
  cp = CarInterface.get_non_essential_params(CAR.LEXUS_ES_TSS2)
  sp = CarInterface.get_non_essential_params_sp(cp, CAR.LEXUS_ES_TSS2)
  assert cp.openpilotLongitudinalControl
  with OpenpilotPrefix():
    params = Params()
    params.put_bool('SmartCruiseControlVision', False, block=True)
    params.put_bool('SmartCruiseControlMap', False, block=True)
    if priority is not None:
      set_set_speed_priority(priority)

    planner = LongitudinalPlanner(cp, sp, init_v=scene.start_speed)
    track = Track(0, float(scene.start_speed), KalmanParams(DT_MDL))
    n = round(scene.duration / DT_MDL)
    t, v, a, source, gap = [], [], [], [], []
    v_ego, a_ego, x_ego = scene.start_speed, 0., 0.
    lead = scene.lead
    if lead is not None:
      lead.x = None
    set_kph = scene.set_speed * CV.MS_TO_KPH
    for i in range(n):
      now = i * DT_MDL
      if lead is not None and lead.active(now) and lead.x is None:
        lead.x = x_ego + lead.distance
      has_lead = lead is not None and lead.x is not None and lead.active(now)

      model = log.ModelDataV2()
      for j, model_lead in enumerate(model.init('leadsV3', len(ModelConstants.LEAD_T_OFFSETS))):
        model_lead.prob = 0.
        model_lead.probTime = ModelConstants.LEAD_T_OFFSETS[j]
        model_lead.t = ModelConstants.LEAD_T_IDXS
        model_lead.x = (200. + (v_ego + 10.) * LEAD_T).tolist()
        model_lead.v = [(v_ego + 10.)] * len(LEAD_T)
        model_lead.a = [0.] * len(LEAD_T)

      radar = log.RadarState()
      if has_lead:
        d_rel = max(0., lead.x - x_ego)
        track.update(d_rel, 0.0, lead.speed - v_ego, lead.speed)
        radar.leadOne = log.RadarState.LeadData(**track.get_RadarState(1.))
        for j, model_lead in enumerate(model.leadsV3):
          model_lead.prob = 1. if j == 0 else 0.
          model_lead.x = (d_rel + RADAR_TO_CAMERA + lead.speed * LEAD_T).tolist()
          model_lead.v = [lead.speed] * len(LEAD_T)
          model_lead.a = [0.] * len(LEAD_T)

      a_model, yaw_rate = scene.model(now, v_ego) if scene.model is not None else (0., 0.)
      model.action.desiredAcceleration = float(a_model)
      model.position.t = T_PLAN.tolist()
      model.position.x = (v_ego * T_PLAN + 0.5 * a_model * T_PLAN ** 2).tolist()
      model.velocity.x = np.maximum(v_ego + a_model * T_PLAN, 0.).tolist()
      model.acceleration.x = [a_model] * len(T_PLAN)
      model.orientationRate.z = [yaw_rate] * len(T_PLAN)

      car_state = car.CarState(vEgo=v_ego, aEgo=a_ego, vCruise=set_kph, vCruiseCluster=set_kph, standstill=v_ego < 0.01)
      car_state.cruiseState.enabled = True
      sm = {
        'radarState': radar,
        'modelV2': model,
        'carState': car_state,
        'controlsState': log.ControlsState(longControlState=LongCtrlState.pid,
                                           forceDecel=bool(scene.force_decel and scene.force_decel(now))),
        'selfdriveState': log.SelfdriveState(enabled=True, personality=scene.personality),
        'vehicleParameters': log.VehicleParameters(),
        'carControl': car.CarControl(enabled=True, longActive=True),
        'carStateSP': custom.CarStateSP(),
        'liveMapDataSP': custom.LiveMapDataSP(),
        'gpsLocation': log.GpsLocationData(),
      }
      sm['gpsLocationExternal'] = sm['gpsLocation']

      t.append(now)
      v.append(v_ego)
      gap.append(lead.x - x_ego if has_lead else np.nan)
      planner.update(sm)
      assert planner.mpc.solution_status == 0
      a_cmd = float(planner.output_a_target)
      if planner.output_should_stop:
        a_cmd = min(-0.5, a_cmd)
      a.append(a_cmd)
      source.append(SOURCES[planner.mpc.source])

      a_ego = a_cmd if scene.lag <= 0. else a_ego + (a_cmd - a_ego) * DT_MDL / scene.lag
      v_ego = max(0., v_ego + a_ego * DT_MDL)
      x_ego += v_ego * DT_MDL
      if has_lead:
        lead.x += lead.speed * DT_MDL
    return Result(t, v, a, source, gap)
