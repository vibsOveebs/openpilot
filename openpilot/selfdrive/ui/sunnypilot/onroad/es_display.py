"""Read-only Lexus ES indicators for the comma 3X."""


from opendbc.car.toyota.values import ToyotaFlags


def read_es_display(state) -> tuple[int | None, bool, bool]:
  cp = state.CP
  if cp is None or cp.carFingerprint != "LEXUS_ES_TSS2":
    return None, False, False
  sm = state.sm
  if not state.received_since_started("carState") or not sm.all_checks(["carState"]) or not sm["carState"].canValid:
    return None, False, False

  # Use only the vehicle's native blind-spot reports. Absence is never an all-clear.
  bsm = state.blindspot and bool(cp.flags & ToyotaFlags.HAS_BSM)
  left = bsm and sm["carState"].leftBlindspot
  right = bsm and sm["carState"].rightBlindspot

  percent = None
  services = ["carControl", "carOutput"]
  if all(state.received_since_started(s) for s in services) and sm.all_checks(services) and sm["carControl"].latActive:
    # Toyota normalizes the rate-limited command. Only show 100 at full scale.
    fraction = abs(sm["carOutput"].actuatorsOutput.torque)
    if 0.0 <= fraction <= 1.0:
      percent = min(100, int(fraction * 100 + 1e-5))
  return percent, left, right
