"""Device page only. Reuse telemetry instead of scanning video directories."""


def resource_status(sm) -> str:
  if not sm.all_checks(["deviceState"]):
    return "Waiting for device data"
  device = sm["deviceState"]
  free, used = device.freeSpacePercent, device.memoryUsagePercent
  if not (0 <= free <= 100 and 0 <= used <= 100):
    return "Unavailable"
  return f"{free:.1f}% free  ·  {used}% RAM used"
