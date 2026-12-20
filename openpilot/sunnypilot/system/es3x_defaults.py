"""First-run preferences for the prebuilt 3X. Never override saved choices."""

# Only existing application parameters. Never enable cabin uploads, change
# longitudinal mode or configure a vehicle fingerprint here.
DISPLAY_DEFAULTS = {
  "BlindSpot": True,
  "TorqueBar": True,
  "ShowTurnSignals": True,
  "StandstillTimer": True,
  "LeadDepartAlert": True,
  "GreenLightAlert": True,  # advisory "Check Traffic" cue, never a go signal
  "ChevronInfo": 4,     # distance, speed and time when supported
  "SpeedLimitMode": 2,  # warning only
}


def apply_display_defaults(params):
  for key, value in DISPLAY_DEFAULTS.items():
    if params.get(key) is None:
      params.put(key, value, block=True)
