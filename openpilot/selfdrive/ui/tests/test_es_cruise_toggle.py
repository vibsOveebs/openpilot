"""Hold Set Speed toggle on the Cruise panel. Widgets are mocked; no display, socket or device setting is used."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest import mock

from openpilot.selfdrive.ui.sunnypilot.layouts.settings import cruise
from openpilot.sunnypilot.system import es_cruise


class TestHoldSetSpeedToggle(unittest.TestCase):
  def setUp(self):
    self.dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
    patcher = mock.patch.object(es_cruise, 'settings_path', lambda: self.dir / 'cruise.json')
    patcher.start()
    self.addCleanup(patcher.stop)
    self.layout = object.__new__(cruise.CruiseLayout)
    for name in ('set_speed_toggle', 'icbm_toggle', 'scc_v_toggle', 'scc_m_toggle', 'custom_acc_toggle',
                 'custom_acc_short_increment', 'custom_acc_long_increment', 'sla_settings_button', '_scroller',
                 '_speed_limit_layout'):
      setattr(self.layout, name, mock.Mock())
    self.layout.custom_acc_short_increment.action_item.enabled = True
    self.layout.custom_acc_long_increment.action_item.enabled = True
    self.layout._current_panel = None

  def state(self, **changes):
    car = Obj(brand='toyota', carFingerprint='LEXUS_ES_TSS2', pcmCruise=True, alphaLongitudinalAvailable=False)
    state = Obj(CP=car, CP_SP=Obj(intelligentCruiseButtonManagementAvailable=False), params=mock.Mock(),
                has_longitudinal_control=True, has_icbm=False, is_offroad=lambda: True)
    for k, v in changes.items():
      setattr(state, k, v)
    return state

  def test_enabled_only_with_longitudinal_control(self):
    with mock.patch.object(cruise, 'ui_state', self.state()):
      self.layout._update_state()
    self.layout.set_speed_toggle.action_item.set_enabled.assert_called_with(True)
    with mock.patch.object(cruise, 'ui_state', self.state(has_longitudinal_control=False)):
      self.layout._update_state()
    self.layout.set_speed_toggle.action_item.set_enabled.assert_called_with(False)
    with mock.patch.object(cruise, 'ui_state', self.state(CP=None)):
      self.layout._update_state()
    self.layout.set_speed_toggle.action_item.set_enabled.assert_called_with(False)

  def test_switch_writes_the_private_file(self):
    self.layout._on_set_speed_priority(False)
    self.assertFalse(es_cruise.set_speed_priority_enabled())
    self.layout._on_set_speed_priority(True)
    self.assertTrue(es_cruise.set_speed_priority_enabled())

  def test_panel_shows_the_saved_choice(self):
    self.layout._on_set_speed_priority(False)
    self.layout.show_event()
    self.layout.set_speed_toggle.action_item.set_state.assert_called_with(False)
    self.layout.set_speed_toggle.show_description.assert_called_with(True)


if __name__ == '__main__':
  unittest.main()
