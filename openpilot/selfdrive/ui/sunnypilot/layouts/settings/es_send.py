"""A parked, foreground-only picker. Never connects merely by opening the page."""
import datetime
from pathlib import Path
import threading
import time

import raylib_nb as rl
from openpilot.common.hardware.hw import Paths
from openpilot.selfdrive.ui.sunnypilot.layouts.settings.es_replay import replay_allowed
from openpilot.selfdrive.ui.ui_state import ui_state, device
from openpilot.sunnypilot.system.es_send import Transfer, VIEWS, clips
from openpilot.system.ui.lib.application import gui_app, TextAlignment
from openpilot.system.ui.widgets import Widget
from openpilot.system.ui.widgets.button import Button, ButtonStyle
from openpilot.system.ui.widgets.label import gui_label


class SendClip(Widget):
  def __init__(self):
    super().__init__()
    self.view = "Road"
    self.index = 0
    self.paths = []
    self.session = None
    self.label = ""
    self.buttons = [Button("Newer", lambda: self.choose(-1)), Button("Older", lambda: self.choose(1)),
                    Button("Camera", self.camera), Button("Connect", self.connect, button_style=ButtonStyle.PRIMARY)]
    self.send = Button("Codes match · Send", self.approve, button_style=ButtonStyle.PRIMARY)
    self.close = Button("Close", self.exit_page)

  def show_event(self):
    super().show_event()
    self.refresh()

  def refresh(self):
    self.index = 0
    try:
      self.paths = clips(Path(Paths.log_root()), self.view)
    except OSError:
      self.paths = []
    self.choose(0)

  def choose(self, change):
    if self.session:
      return
    if not self.paths:
      self.label = f"{self.view}  ·  No completed clips"
      return
    self.index = max(0, min(self.index + change, len(self.paths)-1))
    try:
      stamp = datetime.datetime.fromtimestamp(self.paths[self.index].stat().st_mtime)
      self.label = f"{self.view}  ·  Ends {stamp:%b %d  %H:%M:%S}  ·  {self.index+1} of {len(self.paths)}"
    except (OSError, ValueError, OverflowError):
      self.paths = []
      self.label = "Clip expired. Choose another camera."

  def camera(self):
    if not self.session:
      views = list(VIEWS)
      self.view = views[(views.index(self.view)+1) % len(views)]
      self.refresh()

  def connect(self):
    if not self.session and self.paths and replay_allowed(ui_state):
      self.session = Transfer()
      threading.Thread(target=self.session.run, args=(self.paths[self.index], self.view), daemon=True).start()

  def approve(self):
    if self.session and self.session.code and self.session.allowed() and replay_allowed(ui_state):
      self.session.confirm.set()

  def exit_page(self):
    if self.session:
      self.session.stop()
    if gui_app.get_active_widget() is self:
      gui_app.pop_widget()

  def hide_event(self):
    if self.session:
      self.session.stop()
    super().hide_event()

  def _render(self, rect):
    if not device.awake or not replay_allowed(ui_state) or gui_app.get_active_widget() is not self:
      self.exit_page()
      return
    x, y, w, h = rect.x, rect.y, rect.width, rect.height
    rl.draw_rectangle_rec(rect, rl.BLACK)
    def line(offset, text, size):
      gui_label(rl.Rectangle(x, y+offset*h, w, 105), text, font_size=size, alignment=TextAlignment.CENTER)
    line(.04, self.label, 56)
    if self.session:
      s = self.session
      s.heartbeat = time.monotonic()
      if time.monotonic() > s.deadline and not s.done:
        s.stop()
      line(.22, s.status, 46)
      if s.code and not s.confirm.is_set() and not s.done:
        line(.39, s.code, 78)
        self.send.render(rl.Rectangle(x+w*.24, y+h*.59, w*.52, h*.14))
    else:
      line(.20, "After Android Auto disconnects, join your phone hotspot.", 45)
      line(.34, "Open ES Clips on your phone and tap Receive.", 45)
      for i, button in enumerate(self.buttons):
        button.set_enabled(i == 2 or bool(self.paths))
        button.render(rl.Rectangle(x+w*(.02+.245*i), y+h*.56, w*.225, h*.16))
    self.close.render(rl.Rectangle(x+w*.32, y+h*.79, w*.36, h*.14))
