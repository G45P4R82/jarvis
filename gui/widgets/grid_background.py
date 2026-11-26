"""
GridBackground: fundo cyberpunk com grid sutil + vinheta radial +
HUD decorativo no canto superior direito.
"""
from __future__ import annotations

import time
import random

from kivy.clock import Clock
from kivy.graphics import Color, Line, Rectangle
from kivy.uix.widget import Widget

from ..theme import BG_DEEP, GRID, CYAN_DEEP, CYAN_DIM, TEXT_FAINT, GRID_SIZE


class GridBackground(Widget):
    """Fundo da aplicação: preenche o parent inteiro, se auto-redesenha."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.size_hint = (1, 1)
        self.bind(pos=self._redraw, size=self._redraw)
        # pequena oscilação no "scan line"
        self._scan_y = 0.0
        self._scan_dir = 1
        self._uptime = time.time()
        Clock.schedule_interval(self._tick, 1 / 30)

    def _tick(self, dt):
        # scan line desce devagar e volta
        self._scan_y += self._scan_dir * dt * 60
        if self._scan_y > self.height:
            self._scan_dir = -1
        elif self._scan_y < 0:
            self._scan_dir = 1
            self._scan_y = 0
        self._redraw()

    def _redraw(self, *_):
        self.canvas.clear()
        with self.canvas:
            # fundo base
            Color(*BG_DEEP)
            Rectangle(pos=self.pos, size=self.size)

            # grid
            Color(GRID[0], GRID[1], GRID[2], 0.08)
            x = self.x
            while x < self.right:
                Line(points=[x, self.y, x, self.top], width=1)
                x += GRID_SIZE
            y = self.y
            while y < self.top:
                Line(points=[self.x, y, self.right, y], width=1)
                y += GRID_SIZE

            # corner brackets (4 cantos)
            self._corner_brackets()

            # scan line sutil
            Color(CYAN_DIM[0], CYAN_DIM[1], CYAN_DIM[2], 0.05)
            Rectangle(pos=(self.x, self.y + self._scan_y), size=(self.width, 1))

    def _corner_brackets(self):
        """Pequenos ⌐¬L⌐ nos 4 cantos com stroke ciano."""
        s = 18  # tamanho do bracket
        off = 8  # distância da borda
        Color(CYAN_DIM[0], CYAN_DIM[1], CYAN_DIM[2], 0.5)
        # top-left
        Line(points=[self.x + off, self.top - off - s,
                     self.x + off, self.top - off,
                     self.x + off + s, self.top - off], width=1)
        # top-right
        Line(points=[self.right - off - s, self.top - off,
                     self.right - off, self.top - off,
                     self.right - off, self.top - off - s], width=1)
        # bottom-left
        Line(points=[self.x + off, self.y + off + s,
                     self.x + off, self.y + off,
                     self.x + off + s, self.y + off], width=1)
        # bottom-right
        Line(points=[self.right - off - s, self.y + off,
                     self.right - off, self.y + off,
                     self.right - off, self.y + off + s], width=1)
