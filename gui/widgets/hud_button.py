"""
HudButton: botão retangular com cantos chanfrados,
borda ciano stroke-only, label em caps + atalho opcional.
"""
from __future__ import annotations

from kivy.clock import Clock
from kivy.graphics import Color, Line, Mesh, Rectangle
from kivy.properties import StringProperty, BooleanProperty, ListProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.widget import Widget

from ..theme import (
    CYAN, CYAN_SOFT, CYAN_DIM, TEXT, TEXT_DIM, TEXT_MUTED,
    FONT_DISPLAY, FONT_MONO, FS_BODY, FS_TINY, BG_PANEL, AMBER, RED,
)
from ..animations import SmoothValue
from kivy.core.text import Label as CoreLabel


class HudButton(ButtonBehavior, Widget):
    text = StringProperty("BUTTON")
    shortcut = StringProperty("")
    accent = ListProperty(list(CYAN))    # cor principal (borda e label)
    active = BooleanProperty(False)       # estado "ativo/ligado" com animação pulsando

    def __init__(self, text="BUTTON", shortcut="", accent=None, **kw):
        super().__init__(**kw)
        self.text = text
        self.shortcut = shortcut
        if accent is not None:
            self.accent = list(accent)
        self.size_hint = kw.get("size_hint", (1, None))
        self.height = kw.get("height", 52)
        self._hover = 0.0            # 0..1 easing
        self._press = 0.0            # flash ao clicar
        self._hover_target = 0.0
        self._pulse_phase = 0.0
        self._glow = SmoothValue(0.0, speed=10)
        self.bind(pos=self._redraw, size=self._redraw,
                  text=self._redraw, shortcut=self._redraw,
                  accent=self._redraw, active=self._redraw,
                  state=self._on_state)
        Clock.schedule_interval(self._tick, 1 / 60)

    # ---------- interação ----------
    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos) and self.disabled is False:
            self._press = 1.0
            self._hover_target = 1.0
        return super().on_touch_down(touch)

    def _on_state(self, *_):
        self._hover_target = 1.0 if self.state == "down" else 0.3 if self.collide_point(*self.last_touch.pos if self.last_touch else (-1, -1)) else 0.0
        self._redraw()

    def on_touch_move(self, touch):
        # hover (sem evento de mouse-move no kivy, aproximado)
        self._hover_target = 0.4 if self.collide_point(*touch.pos) else 0.0
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        self._hover_target = 0.0
        return super().on_touch_up(touch)

    def _tick(self, dt):
        # easing
        k = 1 - pow(0.001, dt)
        self._hover += (self._hover_target - self._hover) * k
        self._press *= 0.9
        self._pulse_phase = (self._pulse_phase + dt) % 10
        self._glow.tick(dt)
        if self.active:
            # pulso constante quando ativo
            import math
            g = 0.3 + 0.3 * math.sin(self._pulse_phase * 2 * math.pi * 1.2)
            self._glow.set_target(g)
        else:
            self._glow.set_target(0.0)
        self._redraw()

    # ---------- desenho ----------
    def _chamfer_points(self, chamfer=10):
        """Retorna polígono (lista de pontos) do retângulo chanfrado top-right e bottom-left."""
        x, y, w, h = self.x, self.y, self.width, self.height
        c = chamfer
        return [
            x,       y + c,          # bottom-left-chamfer start
            x + c,   y,              # bottom-left-chamfer end
            x + w,   y,              # bottom-right
            x + w,   y + h - c,      # top-right-chamfer start
            x + w - c, y + h,        # top-right-chamfer end
            x,       y + h,          # top-left
            x,       y + c,          # fecha
        ]

    def _redraw(self, *_):
        self.canvas.clear()
        if self.width < 4 or self.height < 4:
            return
        ar, ag, ab, aa = self.accent
        hover = max(self._hover, self._press, self._glow.value)

        with self.canvas:
            # fundo (preenchimento sutil, cresce com hover)
            fill_alpha = 0.06 + 0.15 * hover
            Color(ar, ag, ab, fill_alpha)
            pts = self._chamfer_points()
            # Kivy Mesh pra polígono preenchido
            vertices = []
            indices = []
            # triangulate como fan a partir do centro
            cx = sum(pts[0::2]) / (len(pts) // 2)
            cy = sum(pts[1::2]) / (len(pts) // 2)
            vertices.extend([cx, cy, 0, 0])
            n = len(pts) // 2
            for i in range(n):
                vertices.extend([pts[i * 2], pts[i * 2 + 1], 0, 0])
            for i in range(1, n):
                indices.extend([0, i, i + 1 if i + 1 <= n else 1])
            indices.extend([0, n, 1])
            Mesh(vertices=vertices, indices=indices, mode="triangle_fan")

            # glow externo quando ativo
            if hover > 0.01:
                Color(ar, ag, ab, 0.15 * hover)
                Line(points=pts, width=3)

            # borda principal stroke
            border_a = 0.55 + 0.45 * hover
            Color(ar, ag, ab, border_a)
            Line(points=pts, width=1.4)

            # ticks decorativos nas laterais (3 ticks à esquerda e direita)
            Color(ar, ag, ab, 0.4)
            for i in range(3):
                frac = 0.25 + i * 0.25
                py = self.y + self.height * frac
                Line(points=[self.x, py, self.x + 4, py], width=1)
                Line(points=[self.right - 4, py, self.right, py], width=1)

            # label principal
            label = CoreLabel(
                text=self.text,
                font_size=FS_BODY,
                color=(ar, ag, ab, 0.85 + 0.15 * hover),
                font_name=FONT_DISPLAY if FONT_DISPLAY else "Roboto",
                bold=True,
            )
            label.refresh()
            tex = label.texture
            tw, th = tex.size
            ty = self.center_y - th / 2 + (6 if self.shortcut else 0)
            Color(ar, ag, ab, 0.9 + 0.1 * hover)
            Rectangle(texture=tex, pos=(self.center_x - tw / 2, ty), size=(tw, th))

            # atalho embaixo
            if self.shortcut:
                sub = CoreLabel(
                    text=self.shortcut,
                    font_size=FS_TINY,
                    color=(TEXT_MUTED[0], TEXT_MUTED[1], TEXT_MUTED[2], 1),
                    font_name=FONT_MONO if FONT_MONO else "RobotoMono",
                )
                sub.refresh()
                stex = sub.texture
                stw, sth = stex.size
                Color(ar, ag, ab, 0.45)
                Rectangle(texture=stex, pos=(self.center_x - stw / 2, self.y + 4), size=(stw, sth))
