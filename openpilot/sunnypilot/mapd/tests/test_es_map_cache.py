"""Malformed GPS or speed-limit cache entries must not terminate mapd_manager."""
from unittest.mock import MagicMock, Mock

from openpilot.cereal import messaging
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.sunnypilot.mapd.live_map_data.osm_map_data import OsmMapData
from openpilot.sunnypilot.navd.helpers import Coordinate, coordinate_from_param


class TestMapCache(OpenpilotTestCase):
  def test_interrupted_seed(self):
    params = Params()
    for raw in ('null', '1', '[1]', '{"latitude":NaN,"longitude":2}', '{"latitude":true,"longitude":2}', '{'):
      params.put("LastGPSPositionFused", raw, block=True)
      self.assertIsNone(coordinate_from_param("LastGPSPositionFused", params))
    data = OsmMapData()
    self.assertIsNone(data.last_position)
    data.tick()

  def test_invalid_limit_then_recovery(self):
    data = OsmMapData()
    data.last_position = Coordinate(0, 1)
    data.pm = Mock()
    for section in ([1], {'speedlimit': None}, {'speedlimit': 'bad'}, {'speedlimit': 20},
                    {'speedlimit': 15, 'latitude': 'bad', 'longitude': 1},
                    {'speedlimit': 15, 'latitude': 91, 'longitude': 1},
                    {'speedlimit': True, 'latitude': 0, 'longitude': 1}):
      data.mem_params.put("NextMapSpeedLimit", section, block=True)
      data.publish()
      msg = data.pm.send.call_args.args[1].liveMapDataSP
      self.assertFalse(msg.speedLimitAheadValid)
      self.assertEqual((msg.speedLimitAhead, msg.speedLimitAheadDistance), (0, 0))
    data.mem_params.put("NextMapSpeedLimit", {'speedlimit': 15, 'latitude': 0, 'longitude': 1.001}, block=True)
    data.publish()
    msg = data.pm.send.call_args.args[1].liveMapDataSP
    self.assertTrue(msg.speedLimitAheadValid)
    self.assertEqual(msg.speedLimitAhead, 15)
    self.assertAlmostEqual(msg.speedLimitAheadDistance, 111.2, delta=0.1)

  def test_current_limit(self):
    data = OsmMapData()
    for invalid in (float('nan'), float('inf'), -1., 999.):
      data.mem_params.put("MapSpeedLimit", invalid, block=True)
      self.assertEqual(data.get_current_speed_limit(), 0.)
    data.mem_params.put("MapSpeedLimit", 17.5, block=True)
    self.assertEqual(data.get_current_speed_limit(), 17.5)

  def test_invalid_live_fix_does_not_replace_good_position(self):
    data = OsmMapData()
    data.pm = Mock()
    msg = messaging.new_message('gpsLocationSP', valid=True)
    loc = msg.gpsLocationSP
    loc.hasFix = loc.gpsOK = True
    loc.latitude, loc.longitude = 33., -117.
    data.sm = MagicMock(valid={'gpsLocationSP': True})
    data.sm.__getitem__.return_value = loc
    data.update_location()
    data.publish()
    self.assertTrue(data.pm.send.call_args.args[1].valid)
    loc.latitude = float('nan')
    data.update_location()
    data.publish()
    self.assertFalse(data.pm.send.call_args.args[1].valid)
    self.assertEqual(data.last_position, Coordinate(33., -117.))
