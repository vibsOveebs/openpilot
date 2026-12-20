"""Synthetic frames only. No sockets, vehicle or device writes."""
from types import SimpleNamespace as Obj
from unittest import TestCase

from opendbc.can import CANPacker
from opendbc.car import gen_empty_fingerprint, structs
from opendbc.car.toyota.interface import CarInterface
from opendbc.car.toyota.values import CAR, ToyotaFlags
from openpilot.selfdrive.ui.sunnypilot.onroad.es_display import read_es_display


class Streams(dict):
  stale = None

  def all_checks(self, services):
    return self.stale not in services


class TestEsDisplay(TestCase):
  def setUp(self):
    self.model = CAR.LEXUS_ES_TSS2
    fp = gen_empty_fingerprint()
    fp[0][0x3f6] = 8
    cp = CarInterface.get_params(self.model, fp, [], False, False, False)
    extra = CarInterface.get_params_sp(cp, self.model, fp, [], False, False, False)
    self.ci = CarInterface(cp, extra)
    self.packers = [(p, CANPacker(p.dbc_name)) for p in self.ci.can_parsers.values()]
    self.n = 0
    self.cc = structs.CarControl()
    self.cc.latActive = True
    streams = Streams(carControl=self.cc, carOutput=Obj(actuatorsOutput=self.cc.actuators))
    self.ui = Obj(CP=cp, sm=streams, blindspot=True, es_camera=Obj(warning=False), es_edge=Obj(warning=False),
                  received_since_started=lambda s: True)
    self.frame()
    self.frame()

  def frame(self, main=False, brake=False, left=False, right=False):
    self.n += 1
    values = {
      "PCM_CRUISE_2": {"MAIN_ON": main, "SET_SPEED": 0},
      "PCM_CRUISE": {"CRUISE_ACTIVE": 0, "GAS_RELEASED": 1},
      "BRAKE_MODULE": {"BRAKE_PRESSED": brake},
      "BSM": {"L_ADJACENT": left, "R_APPROACHING": right},
      "EPS_STATUS": {"LKA_STATE": 1},
      "WHEEL_SPEEDS": {"WHEEL_SPEED_" + side: 55 for side in ("FR", "FL", "RL", "RR")},
    }
    packets = []
    for parser, packer in self.packers:
      for addr in parser.message_states:
        name = parser.dbc.addr_to_msg[addr].name
        packets.append(packer.make_can_msg(addr, parser.bus, values.get(name, {})))
    cs, _ = self.ci.update([(self.n * 10_000_000, packets)])
    self.ui.sm["carState"] = cs
    return cs

  def test_es_configuration(self):
    cp = self.ui.CP
    self.assertEqual(cp.carFingerprint, "LEXUS_ES_TSS2")
    self.assertEqual(cp.brand, "toyota")
    self.assertTrue(cp.flags & ToyotaFlags.HAS_BSM)
    self.assertFalse(cp.radarUnavailable)
    self.assertTrue(cp.openpilotLongitudinalControl)
    self.assertEqual(cp.steerControlType, "torque")
    self.assertFalse(cp.steerAtStandstill)

  def test_main_and_brake_without_set_speed(self):
    for main, brake in [(False, False), (True, False), (True, True), (False, True)]:
      cs = self.frame(main, brake)
      self.assertTrue(cs.canValid)
      self.assertEqual((cs.cruiseState.available, cs.brakePressed), (main, brake))
      self.assertFalse(cs.cruiseState.enabled)
      self.assertEqual(cs.cruiseState.speed, 0)

  def test_both_sides_and_data_loss(self):
    for left, right in [(True, False), (False, True), (True, True), (False, False)]:
      self.frame(left=left, right=right)
      self.assertEqual(read_es_display(self.ui), (0, left, right))
    self.frame(left=True)
    self.ui.sm.stale = "carOutput"
    self.assertEqual(read_es_display(self.ui), (None, True, False))
    self.ui.sm.stale = "carState"
    self.assertEqual(read_es_display(self.ui), (None, False, False))
    self.ui.sm.stale = None
    self.ui.blindspot = False
    self.assertEqual(read_es_display(self.ui), (0, False, False))
    self.ui.blindspot = True
    self.ui.CP.flags &= ~ToyotaFlags.HAS_BSM.value
    self.assertEqual(read_es_display(self.ui), (0, False, False))
    self.ui.sm["carState"].canValid = False
    self.assertEqual(read_es_display(self.ui), (None, False, False))

  def test_percent_scale_and_guardrails(self):
    for n in range(-1500, 1501):
      self.cc.actuators.torque = n / 1500
      self.assertEqual(read_es_display(self.ui)[0], abs(n) // 15)
    for value in [float("nan"), float("inf"), -1.2, 1.2]:
      self.cc.actuators.torque = value
      self.assertIsNone(read_es_display(self.ui)[0])
    self.cc.actuators.torque = 0.5
    self.cc.latActive = False
    self.assertIsNone(read_es_display(self.ui)[0])
    self.cc.latActive = True
    self.ui.received_since_started = lambda s: s != "carControl"
    self.assertIsNone(read_es_display(self.ui)[0])
    self.ui.received_since_started = lambda s: True
    for cp in (None, Obj(carFingerprint="LEXUS_ES")):
      self.ui.CP = cp
      self.assertEqual(read_es_display(self.ui), (None, False, False))

  def test_controller_output_tracks_the_limited_command(self):
    self.frame(main=True)
    self.cc.actuators.torque = 1.0
    extra = structs.CarControlSP()
    for i in range(1, 11):
      act, _ = self.ci.apply(self.cc.as_reader(), extra, i * 10_000_000)
      self.ui.sm["carOutput"].actuatorsOutput = act
      self.assertEqual(act.torqueOutputCan, 15 * i)
      self.assertEqual(read_es_display(self.ui)[0], i)
    self.cc.latActive = False
    act, _ = self.ci.apply(self.cc.as_reader(), extra, 110_000_000)
    self.assertEqual(act.torqueOutputCan, 0)
