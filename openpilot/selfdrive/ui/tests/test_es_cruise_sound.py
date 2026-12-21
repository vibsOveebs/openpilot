from openpilot.cereal import log
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.ui.soundd import AudibleAlert, Soundd


class State(dict):
  def __init__(self, alert_type, sound, enabled=True, valid=True):
    super().__init__(selfdriveState=log.SelfdriveState(enabled=enabled, alertType=alert_type, alertSound=sound))
    self.updated = {'selfdriveState': True}
    self.valid = {'selfdriveState': valid}


class TestEsCruiseSound(OpenpilotTestCase):
  def test_cruise_chime_once(self):
    for quiet in (False, True):
      for event in ('pcmEnable/enable', 'buttonEnable/enable'):
        audio = Soundd()
        audio.enabled = quiet
        sm = State(event, AudibleAlert.engage)
        audio.get_audible_alert(sm)
        self.assertTrue(audio.get_sound_data(12000).any())
        audio.get_audible_alert(sm)
        self.assertEqual(audio.current_sound_frame, 12000)
        audio.get_audible_alert(State('', AudibleAlert.none))
        audio.get_sound_data(48000)
        self.assertEqual(audio.current_sound_frame, len(audio.loaded_sounds[AudibleAlert.engage]))
        self.assertFalse(audio.get_sound_data(4096).any())

  def test_no_false_confirmation_or_delayed_playback(self):
    for state in (State('lkasEnable/enable', AudibleAlert.engage),
                  State('pcmEnable/enable', AudibleAlert.engage, enabled=False),
                  State('pcmEnable/enable', AudibleAlert.engage, valid=False),
                  State('', AudibleAlert.none)):
      audio = Soundd()
      audio.enabled = True
      audio.get_audible_alert(state)
      self.assertFalse(audio.get_sound_data(12000).any())
      audio.enabled = False
      self.assertFalse(audio.get_sound_data(12000).any())

  def test_critical_alert_interrupts_chime(self):
    audio = Soundd()
    audio.enabled = True
    audio.get_audible_alert(State('pcmEnable/enable', AudibleAlert.engage))
    audio.get_sound_data(4096)
    audio.get_audible_alert(State('controlsMismatch/immediateDisable', AudibleAlert.warningImmediateSystem))
    self.assertEqual(audio.current_alert, AudibleAlert.warningImmediateSystem)
    self.assertTrue(audio.get_sound_data(12000).any())
