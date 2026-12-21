from pathlib import Path
from openpilot.cereal import log

for name in ('clear', 'leadOne', 'leadTwo'):
  radar = log.RadarState.new_message()
  if name != 'clear':
    lead = getattr(radar, name)
    lead.present = True
    lead.dRel = 40.
    lead.vLead = lead.vLeadK = 20.
    lead.vRel = -5.
    lead.aLeadTau = 1.5
    lead.modelProb = .98
    lead.radar = True
  Path(name + '.bin').write_bytes(radar.to_bytes())
