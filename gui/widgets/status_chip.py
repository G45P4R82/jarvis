"""
StatusChip: chip minimalista ON/OFF.
Formato: [ ◉ LABEL ]  — ponto colorido + label em mono caps.
"""
from __future__ import annotations

from kivy.clock import Clock
from kivy.graphics import Color, Ellipse, Line, Rectangle
from kivy.properties import StringProperty, BooleanProperty, ListProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.widget import Widget
from kivy.core.text import Label as CoreLabel

from ..theme import (
    CYAN, CYAN_DIM, GREEN, TEXT_MUTED, TEXT_DIM, FONT_MONO, FS_SMALL,
)
from ..animations import SmoothValue


class StatusChip(ButtonBehavior, Widget):
    label = StringProperty("CHIP")
    active = BooleanProperty(False)
    read_only = BooleanProperty(False)     # True = não clicável, só display

    def __init__(self, label="CHIP", active=False, read_only=False,
                 on_toggle=None, **kw):
        super().__init__(**kw)
        self.label = label
        self.active = active
        self.read_only = read_only
        self._on_toggle = on_toggle
        self.size_hint = kw.get("size_hint", (None, None))
        self._alpha = SmoothValue(1.0 if active else 0.3, speed=12)
        self.bind(active=self._on_active_change,
                  label=self._redraw,
                  pos=self._redraw, size=self._redraw)
        Clock.schedule_interval(self._tick, 1 / 30)
        self._update_size()

    def _update_size(self):
        # calcular tamanho aproximado baseado no texto
        lbl = CoreLabel(text=self.label, font_size=FS_SMALL,
                        font_name=FONT_MONO if FONT_MONO else "RobotoMono",
                        bold=True)
        lbl.refresh()
        w, h = lbl.texture.size
        self.size = (w + 42, max(h + 10, 22))

    def _on_active_change(self, *_):
        self._alpha.set_target(1.0 if self.active else 0.3)
        self._redraw()

    def _tick(self, dt):
        self._alpha.tick(dt)
        self._redraw()

    def on_release(self):
        if not self.read_only:
            self.active = not self.active
            if self._on_toggle:
                self._on_toggle(self.active)

    def _redraw(self, *_):
        self.canvas.clear()
        if self.width < 10:
            return
        with self.canvas:
            # fundo sutil
            Color(0.05, 0.11, 0.17, 0.5)
            Rectangle(pos=self.pos, size=self.size)
            # borda stroke
            edge = CYAN if self.active else CYAN_DIM
            Color(edge[0], edge[1], edge[2], 0.4 + 0.4 * self._alpha.value)
            Line(rectangle=(self.x + 0.5, self.y + 0.5, self.width - 1, self.height - 1), width=1)

            # dot
            dot_size = 7
            dot_x = self.x + 8
            dot_y = self.center_y - dot_size / 2
            dot_color = GREEN if self.active else TEXT_MUTED
            # glow
            Color(dot_color[0], dot_color[1], dot_color[2], 0.3 * self._alpha.value)
            Ellipse(pos=(dot_x - 2, dot_y - 2), size=(dot_size + 4, dot_size + 4))
            Color(dot_color[0], dot_color[1], dot_color[2], 1)
            Ellipse(pos=(dot_x, dot_y), size=(dot_size, dot_size))

            # label
            lbl = CoreLabel(text=self.label, font_size=FS_SMALL,
                            color=(TEXT_DIM[0], TEXT_DIM[1], TEXT_DIM[2],
                                   0.6 + 0.4 * self._alpha.value),
                            font_name=FONT_MONO if FONT_MONO else "RobotoMono",
                            bold=True)
            lbl.refresh()
            tex = lbl.texture
            tw, th = tex.size
            Color(TEXT_DIM[0], TEXT_DIM[1], TEXT_DIM[2],
                  0.7 + 0.3 * self._alpha.value)
            Rectangle(texture=tex, pos=(dot_x + dot_size + 6, self.center_y - th / 2),
                      size=(tw, th))
