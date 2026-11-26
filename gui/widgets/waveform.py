"""
WaveformVisualizer: 48 barras verticais reagindo ao nível RMS.
"""
from __future__ import annotations

import random
from collections import deque

from kivy.clock import Clock
from kivy.graphics import Color, Rectangle
from kivy.uix.widget import Widget

from ..theme import CYAN, CYAN_DIM, CYAN_DEEP, BG_PANEL


class WaveformVisualizer(Widget):
    BARS = 48

    def __init__(self, **kw):
        super().__init__(**kw)
        self.size_hint = kw.get("size_hint", (1, None))
        self.height = kw.get("height", 46)
        self._level = 0.0
        self._target_level = 0.0
        self._bars = [0.0] * self.BARS
        self._velocities = [0.0] * self.BARS
        Clock.schedule_interval(self._tick, 1 / 30)
        self.bind(pos=self._redraw, size=self._redraw)

    def set_level(self, v: float):
        self._target_level = max(0.0, min(1.0, float(v)))

    def _tick(self, dt):
        # ease atual
        self._level += (self._target_level - self._level) * 0.4
        # shift barras pra esquerda (uma por frame ~30fps)
        self._bars.pop(0)
        # nova barra à direita: nível com variação aleatória sutil
        jitter = random.uniform(0.9, 1.1)
        new = self._level * jitter
        # sempre mostra uma "linha base" fraca mesmo em silêncio
        new = max(new, 0.05 * random.random())
        self._bars.append(new)
        # decay das barras mais antigas
        for i in range(len(self._bars)):
            self._bars[i] *= 0.985
        self._redraw()

    def _redraw(self, *_):
        self.canvas.clear()
        if self.width < 10 or self.height < 4:
            return
        bar_w = self.width / self.BARS
        gap = max(1.0, bar_w * 0.25)
        bw = max(1.0, bar_w - gap)
        with self.canvas:
            # fundo leve
            Color(BG_PANEL[0], BG_PANEL[1], BG_PANEL[2], 0.35)
            Rectangle(pos=self.pos, size=self.size)
            # barras
            for i, v in enumerate(self._bars):
                h = max(2.0, v * self.height)
                # cor: gradient simples - mais claro com altura
                a = 0.4 + 0.5 * v
                Color(CYAN[0], CYAN[1], CYAN[2], a)
                Rectangle(
                    pos=(self.x + i * bar_w + gap / 2, self.center_y - h / 2),
                    size=(bw, h),
                )
