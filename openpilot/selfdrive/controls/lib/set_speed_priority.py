"""Set-speed priority: the driver's set speed is the target on a clear road.

openpilot 1.0 lets the driving model choose the car's speed and treats the set speed as a
ceiling. The planner takes the lowest of the lead planner, the cruise law and the model's
acceleration, so the model holds the car under the set speed whenever it prefers a lower
scene speed. On a clear road the model may still accelerate as it likes, but it can no longer
hold the car under the set speed: CruiseEase finishes the climb gently whenever the model
eases off early. Every slowdown the model can justify still applies: a tracked lead, a curve,
a stop, braking, or a plan that loses speed.
"""
import numpy as np

from openpilot.common.realtime import DT_MDL

A_BRAKE = -0.5  # m/s^2 the model must request before it counts as braking
V_PLAN_DROP = 3.0  # m/s the model's plan loses before it counts as slowing, about 7 mph over its horizon
V_MIN = 5.0  # m/s below which stops, creeps and launches stay with the model
CLEAR_TIME = 0.5  # s a lead or curve must be gone
HOLD_TIME = 2.0  # s a model slowdown must be over before the set speed takes over
REJECT_TIME = 4.0  # s of set-speed driving after which a new slowdown is not a rejection
TRUST_TIME = 20.0  # s of set-speed driving that restores HOLD_TIME
HOLD_MAX = 60.0  # s the hold grows to when the model keeps slowing the car again

A_EASE = 0.5  # m/s^2 the gentle climb to the set speed is capped at, about 1 mph per second
V_EASE_GAIN = 0.5  # 1/s; within A_EASE / V_EASE_GAIN of the set speed the climb eases off, slowly enough for a sluggish car
J_EASE = 0.3  # m/s^3 ramp of the gentle climb


class SetSpeedPriority:
  def __init__(self, dt=DT_MDL):
    self.dt = dt
    self.enabled = True
    self.reset()

  def reset(self):
    self.active = False
    self.clear_frames = 0
    self.hold_frames = self._frames(HOLD_MAX)
    self.hold_needed = self._frames(HOLD_TIME)
    self.stint_frames = 0
    self.rejected = False

  def _frames(self, seconds: float) -> int:
    return int(round(seconds / self.dt))

  def update(self, v_ego: float, lead: bool, curve: bool, stop: bool, model_a: float, plan_v) -> bool:
    """Whether the set speed is in charge this frame."""
    if not self.enabled:
      self.reset()
      return False

    # without a plan the model gives no reason to trust the road ahead
    plan_drop = v_ego - min(plan_v) if len(plan_v) else V_PLAN_DROP
    slowing = stop or model_a <= A_BRAKE or plan_drop >= V_PLAN_DROP
    blocked = lead or curve or v_ego < V_MIN

    if slowing:
      if self.active and self.stint_frames < self._frames(REJECT_TIME) and not self.rejected:
        # the model slowed the car again right after the set speed resumed: wait longer next time
        self.hold_needed = min(self._frames(HOLD_MAX), self.hold_needed * 2)
        self.rejected = True
      self.hold_frames = 0
    else:
      self.hold_frames += 1

    self.clear_frames = 0 if blocked else self.clear_frames + 1
    was_active = self.active
    self.active = not (blocked or slowing) and self.clear_frames >= self._frames(CLEAR_TIME) and self.hold_frames >= self.hold_needed

    if self.active:
      if not was_active:
        self.rejected = False  # each return to the set speed may be rejected once
      self.stint_frames += 1
      if self.stint_frames >= self._frames(TRUST_TIME):
        self.hold_needed = self._frames(HOLD_TIME)
    else:
      self.stint_frames = 0
    return self.active


class CruiseEase:
  """Gentle climb to the set speed, capped well under the full cruise law so the car keeps the
  model's relaxed pace. It only matters when the model asks for less than this."""

  def __init__(self, dt=DT_MDL):
    self.dt = dt
    self.reset()

  def reset(self):
    self.a = 0.0

  def track(self, a: float) -> None:
    # start from wherever the model or the lead left off, so taking the set speed back is a ramp; a brake is never carried over
    self.a = min(max(self.a, 0.0), max(a, 0.0))

  def update(self, v_error: float) -> float:
    target = float(np.clip(V_EASE_GAIN * v_error, -A_EASE, A_EASE))
    step = J_EASE * self.dt
    self.a = float(np.clip(target, self.a - step, self.a + step))
    return self.a
