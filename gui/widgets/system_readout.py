"""
SystemReadout: header com logo J.A.R.V.I.S + CPU/MEM/RELÓGIO.
"""
from __future__ import annotations

import time

import psutil
from kivy.clock import Clock
from kivy.graphics import Color, Ellipse, Line, Rectangle
from kivy.uix.widget import Widget
from kivy.core.text import Label as CoreLabel

from ..theme import (
    CYAN, CYAN_SOFT, CYAN_DIM, TEXT, TEXT_DIM, TEXT_MUTED,
    FONT_DISPLAY, FONT_MONO, FS_H1, FS_SMALL, FS_TINY,
)


class SystemReadout(Widget):
    def __init__(self, version="v1.0", **kw):
        super().__init__(**kw)
        self.size_hint = (1, None)
        self.height = 44
        self.version = version
        self._pulse_t = 0.0
        self._cpu = 0.0
        self._mem = 0.0
        self.bind(pos=self._redraw, size=self._redraw)
        Clock.schedule_interval(self._tick, 1 / 10)
        Clock.schedule_interval(self._sample_sys, 2.0)
        self._sample_sys(0)

    def _sample_sys(self, dt):
        try:
            self._cpu = psutil.cpu_percent(interval=None)
            self._mem = psutil.virtual_memory().percent
        except Exception:
            self._cpu = 0
            self._mem = 0

    def _tick(self, dt):
        self._pulse_t = (self._pulse_t + dt) % 100
        self._redraw()

    def _redraw(self, *_):
        import math
        self.canvas.clear()
        if self.width < 10:
            return

        with self.canvas:
            # linha inferior separadora
            Color(CYAN_DIM[0], CYAN_DIM[1], CYAN_DIM[2], 0.4)
            Line(points=[self.x, self.y, self.right, self.y], width=1)

            # dot pulsante (status online)
            pulse = 0.5 + 0.5 * math.sin(self._pulse_t * 2 * math.pi * 1.2)
            dot_x = self.x + 16
            dot_y = self.center_y
            dot_size = 9
            # glow
            Color(CYAN[0], CYAN[1], CYAN[2], 0.3 * pulse)
            Ellipse(pos=(dot_x - dot_size - 2, dot_y - dot_size - 2),
                    size=(dot_size * 2 + 4, dot_size * 2 + 4))
            Color(CYAN[0], CYAN[1], CYAN[2], 1)
            Ellipse(pos=(dot_x - dot_size / 2, dot_y - dot_size / 2),
                    size=(dot_size, dot_size))

            # logo "J.A.R.V.I.S"
            logo = CoreLabel(
                text="J.A.R.V.I.S",
                font_size=FS_H1,
                color=TEXT,
                font_name=FONT_DISPLAY if FONT_DISPLAY else "Roboto",
                bold=True,
            )
            logo.refresh()
            ltex = logo.texture
            lw, lh = ltex.size
            Color(TEXT[0], TEXT[1], TEXT[2], 1)
            Rectangle(texture=ltex, pos=(dot_x + 16, self.center_y - lh / 2),
                      size=(lw, lh))

            # versão
            ver = CoreLabel(text=self.version, font_size=FS_TINY,
                            color=TEXT_MUTED,
                            font_name=FONT_MONO if FONT_MONO else "RobotoMono")
            ver.refresh()
            vtex = ver.texture
            vw, vh = vtex.size
            Color(TEXT_MUTED[0], TEXT_MUTED[1], TEXT_MUTED[2], 1)
            Rectangle(texture=vtex, pos=(dot_x + 16 + lw + 8, self.center_y - vh / 2 - 2),
                      size=(vw, vh))

            # métricas à direita
            parts = [
                ("CPU", f"{self._cpu:4.1f}%"),
                ("MEM", f"{self._mem:4.1f}%"),
                ("", time.strftime("%H:%M:%S")),
            ]
            cursor_x = self.right - 16
            for label, value in reversed(parts):
                # valor
                val_lbl = CoreLabel(text=value, font_size=FS_SMALL,
                                    color=TEXT,
                                    font_name=FONT_MONO if FONT_MONO else "RobotoMono",
                                    bold=True)
                val_lbl.refresh()
                vtex2 = val_lbl.texture
                vw2, vh2 = vtex2.size
                Color(TEXT[0], TEXT[1], TEXT[2], 1)
                Rectangle(texture=vtex2, pos=(cursor_x - vw2, self.center_y - vh2 / 2),
                          size=(vw2, vh2))
                cursor_x -= vw2 + 4
                # label
                if label:
                    lab = CoreLabel(text=label, font_size=FS_TINY,
                                    color=TEXT_MUTED,
                                    font_name=FONT_MONO if FONT_MONO else "RobotoMono")
                    lab.refresh()
                    ltex2 = lab.texture
                    lw2, lh2 = ltex2.size
                    Color(TEXT_MUTED[0], TEXT_MUTED[1], TEXT_MUTED[2], 1)
                    Rectangle(texture=ltex2, pos=(cursor_x - lw2, self.center_y - lh2 / 2),
                              size=(lw2, lh2))
                    cursor_x -= lw2 + 10
                # separador
                Color(CYAN_DIM[0], CYAN_DIM[1], CYAN_DIM[2], 0.5)
                Line(points=[cursor_x, self.center_y - 8, cursor_x, self.center_y + 8], width=1)
                cursor_x -= 12
