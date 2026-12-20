from types import SimpleNamespace as Obj
from unittest import TestCase
from unittest.mock import MagicMock, patch

from openpilot.selfdrive.ui.onroad import hud_renderer as hud


class TestESSteerCommand(TestCase):
  def setUp(self):
    self.sm = MagicMock()
    self.sm.all_checks.return_value = True
    self.sm.recv_frame = dict.fromkeys(["carControl", "carOutput", "controlsState"], 50)
    self.control = Obj(latActive=True, enabled=False)
    self.output = Obj(torque=0.5)
    self.sm.__getitem__.side_effect = {"carControl": self.control, "carOutput": Obj(actuatorsOutput=self.output)}.__getitem__
    self.state = Obj(sm=self.sm, CP=Obj(carFingerprint="LEXUS_ES_TSS2"), started_frame=10)
    self.rect = Obj(x=30, y=30, width=2100)
    self.graphics = MagicMock()
    self.enterContext(patch.object(hud, "ui_state", self.state))
    self.enterContext(patch.object(hud, "rl", self.graphics))
    self.enterContext(patch.object(hud, "measure_text_cached", return_value=Obj(x=300)))

  def label(self):
    self.graphics.reset_mock()
    hud.HudRenderer._draw_es_steer_command(Obj(_font_semi_bold=None), self.rect)
    call = self.graphics.draw_text_ex.call_args
    return call.args[1] if call else None

  def test_command_magnitude_with_or_without_cruise(self):
    for enabled in (False, True):
      self.control.enabled = enabled
      for torque, pct in [(0, 0), (-0.5, 50), (0.5, 50), (1499 / 1500, 99), (1, 100), (-1, 100)]:
        self.output.torque = torque
        self.assertEqual(self.label(), f"STEER CMD  {pct}%")

  def test_invalid_or_old_data(self):
    for value in (float("nan"), float("inf"), -1.1, 1.1):
      self.output.torque = value
      self.assertIsNone(self.label())
    self.output.torque = 0.5
    self.sm.all_checks.return_value = False
    self.assertIsNone(self.label())
    self.sm.all_checks.return_value = True
    self.sm.recv_frame["carOutput"] = 9
    self.assertIsNone(self.label())

  def test_hidden_outside_scope(self):
    self.control.latActive = False
    self.assertIsNone(self.label())
    self.control.latActive = True
    self.rect.width = 1200
    self.assertIsNone(self.label())
    self.rect.width = 2100
    self.state.CP.carFingerprint = "LEXUS_ES"
    self.assertIsNone(self.label())
    self.state.CP = None
    self.assertIsNone(self.label())
