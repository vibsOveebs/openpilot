"""
Copyright (c) 2021-, Haibin Wen, sunnypilot, and a number of other contributors.

This file is part of sunnypilot and is licensed under the MIT License.
See the LICENSE.md file in the root directory for more details.
"""
import json
import math
import platform

from openpilot.common.params import Params
from openpilot.sunnypilot.mapd.live_map_data.base_map_data import MAX_SPEED_LIMIT, BaseMapData
from openpilot.sunnypilot.navd.helpers import Coordinate, valid_coordinates


def _speed_limit(value) -> float:
  return float(value) if type(value) in (float, int) and 0 < value < MAX_SPEED_LIMIT else 0.0


class OsmMapData(BaseMapData):
  def __init__(self):
    super().__init__()
    self.mem_params = Params("/dev/shm/params") if platform.system() != "Darwin" else self.params

  def update_location(self) -> None:
    location = self.sm['gpsLocationSP']
    self.localizer_valid = (self.sm.valid['gpsLocationSP'] and location.hasFix and
                            valid_coordinates(location.latitude, location.longitude) and math.isfinite(location.bearingDeg))

    if self.localizer_valid:
      self.last_bearing = location.bearingDeg
      self.last_position = Coordinate(location.latitude, location.longitude)

    if self.last_position is None:
      return

    params = {
      "latitude": self.last_position.latitude,
      "longitude": self.last_position.longitude,
    }

    if self.last_bearing is not None:
      params['bearing'] = self.last_bearing

    # mapd reads its position from the memory params as JSON, so write it for the mapd binary.
    # LastGPSPosition is registered as BYTES (ubloxd owns the persistent copy for pigeond),
    # so the JSON payload has to be encoded here.
    self.mem_params.put("LastGPSPosition", json.dumps(params).encode(), block=True)

  def get_current_speed_limit(self) -> float:
    return _speed_limit(self.mem_params.get("MapSpeedLimit"))

  def get_current_road_name(self) -> str:
    return str(self.mem_params.get("RoadName") or "")

  def get_next_speed_limit_and_distance(self) -> tuple[float, float]:
    try:
      section = self.mem_params.get("NextMapSpeedLimit")
    except RecursionError:  # JSON nesting beyond the decoder's limit
      return 0.0, 0.0
    if not isinstance(section, dict) or self.last_position is None:
      return 0.0, 0.0
    limit = _speed_limit(section.get('speedlimit'))
    lat, lon = section.get('latitude'), section.get('longitude')
    if not limit or not valid_coordinates(lat, lon):
      return 0.0, 0.0
    return limit, self.last_position.distance_to(Coordinate(lat, lon))
