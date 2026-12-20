import raylib_nb as rl

from openpilot.system.ui.lib.application import gui_app, FontWeight, FONT_SCALE
from openpilot.system.ui.lib.multilang import tr, tr_noop
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.lib.scroll_panel import GuiScrollPanel
from openpilot.system.ui.lib.wrap_text import wrap_text
from openpilot.system.ui.widgets import Widget

TITLE = tr_noop("Local recordings")
DESCRIPTION = tr_noop(
  "Road and wide road video stay on this device. Cabin video is on by default. "
  "Its full view can include the driver and passengers. Tell everyone before recording."
)
INSTRUCTIONS = tr_noop(
  "Under Toggles, choose whether to record cabin video or audio. Audio is off by default. "
  "Driver monitoring works independently. Under Device, replay the latest clips with the ignition off. "
  "Older clips are erased as space runs low. Anyone with device access may see them.\n\n"
  "Automatic uploads, remote viewing and automatic external copies are disabled. Only a clip you select and confirm can go to ES Clips. "
  "Software downloads and device registration still use the network."
)


class FirehoseLayout(Widget):
  GRAY = rl.Color(68, 68, 68, 255)
  LIGHT_GRAY = rl.Color(228, 228, 228, 255)

  def __init__(self):
    super().__init__()
    self._scroll_panel = GuiScrollPanel()
    self._content_height = 0

  def show_event(self):
    super().show_event()
    self._scroll_panel.set_offset(0)

  def _render(self, rect: rl.Rectangle):
    # Calculate content dimensions
    content_rect = rl.Rectangle(rect.x, rect.y, rect.width, self._content_height)

    # Handle scrolling and render with clipping
    scroll_offset = self._scroll_panel.update(rect, content_rect)
    rl.begin_scissor_mode(int(rect.x), int(rect.y), int(rect.width), int(rect.height))
    self._content_height = self._render_content(rect, scroll_offset)
    rl.end_scissor_mode()

  def _render_content(self, rect: rl.Rectangle, scroll_offset: float) -> int:
    x = int(rect.x + 40)
    y = int(rect.y + 40 + scroll_offset)
    w = int(rect.width - 80)

    # Title (centered)
    title_text = tr(TITLE)  # live translate
    title_font = gui_app.font(FontWeight.MEDIUM)
    text_width = measure_text_cached(title_font, title_text, 100).x
    title_x = rect.x + (rect.width - text_width) / 2
    rl.draw_text_ex(title_font, title_text, rl.Vector2(title_x, y), 100, 0, rl.WHITE)
    y += 200

    # Description
    y = self._draw_wrapped_text(x, y, w, tr(DESCRIPTION), gui_app.font(FontWeight.NORMAL), 45, rl.WHITE)
    y += 40 + 20

    # Separator
    rl.draw_rectangle(x, y, w, 2, self.GRAY)
    y += 30 + 20

    y = self._draw_wrapped_text(x, y, w, tr("Recording uploads disabled"), gui_app.font(FontWeight.BOLD), 56, rl.WHITE)
    y += 40

    # Instructions
    y = self._draw_wrapped_text(x, y, w, tr(INSTRUCTIONS), gui_app.font(FontWeight.NORMAL), 40, self.LIGHT_GRAY)

    # bottom margin + remove effect of scroll offset
    return int(round(y - self._scroll_panel.offset + 40))

  def _draw_wrapped_text(self, x, y, width, text, font, font_size, color):
    wrapped = wrap_text(font, text, font_size, width)
    for line in wrapped:
      rl.draw_text_ex(font, line, rl.Vector2(x, y), font_size, 0, color)
      y += font_size * FONT_SCALE
    return round(y)
