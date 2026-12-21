"""Cruise preferences for the ES 3X branch. Kept in a private file because this fork ships a prebuilt parameter library."""
import json
import os
from pathlib import Path

from openpilot.common.hardware import PC
from openpilot.common.hardware.hw import Paths

SET_SPEED_PRIORITY = "SetSpeedPriority"
DEFAULTS = {SET_SPEED_PRIORITY: True}


def settings_path() -> Path:
  if os.environ.get("OPENPILOT_PREFIX"):
    return Path(Paths.comma_home()) / "es3x-private" / "settings" / "cruise.json"
  return Path(Paths.comma_home() if PC else "/data") / "es3x-private" / "settings" / "cruise.json"


def cruise_settings() -> dict:
  try:
    values = json.loads(settings_path().read_text())
  except (OSError, ValueError):
    return {}
  return {k: values[k] for k in DEFAULTS if isinstance(values, dict) and type(values.get(k)) is bool}


def set_speed_priority_enabled() -> bool:
  return cruise_settings().get(SET_SPEED_PRIORITY, DEFAULTS[SET_SPEED_PRIORITY])


def set_set_speed_priority(enabled: bool) -> None:
  path = settings_path()
  values = cruise_settings()
  values[SET_SPEED_PRIORITY] = bool(enabled)
  path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
  tmp = path.with_name(path.name + ".tmp")
  tmp.write_text(json.dumps(values))
  os.replace(tmp, path)
