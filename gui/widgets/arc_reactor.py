"""
ArcReactor: orbe central JARVIS.
3 anéis concêntricos girando em velocidades diferentes,
esfera interna que respira conforme o nível de áudio,
glow radial, cor por estado.
"""
from __future__ import annotations

import math
import time

from kivy.clock import Clock
from kivy.graphics import Color, Ellipse, Line
from kivy.uix.widget import Widget
from kivy.core.text import Label as CoreLabel

from ..theme import (
    CYAN, CYAN_SOFT, CYAN_DIM, AMBER, RED, TEXT, TEXT_DIM, TEXT_MUTED,
    FONT_DISPLAY, FONT_MONO, FS_H2, FS_SMALL,
    STATE_IDLE, STATE_LISTENING, STATE_RECORDING,
    STATE_TRANSCRIBING, STATE_THINKING, STATE_SPEAKING, STATE_ERROR,
    STATE_CALIBRATING, STATE_COLOR, STATE_LABELS,
)
from ..animations import SmoothValue, lerp_color, pulse


class ArcReactor(Widget):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.size_hint = kw.get("size_hint", (None, None))
        self.size = kw.get("size", (280, 280))
        self._state = STATE_IDLE
        self._level = SmoothValue(0.0, speed=14)
        self._color = SmoothValue(0.0, speed=4)  # não usado diretamente; interp manual
        self._current_color = list(CYAN_DIM)
        self._target_color = list(CYAN_DIM)
        self._phase = 0.0
        self._ring_angles = [0.0, 0.0, 0.0]
        self._ring_speeds = [-0.3, 0.5, -0.8]  # rad/s
        self._base_speed_mult = 1.0
        self._turn_started_at = None
        Clock.schedule_interval(self._tick, 1 / 60)
        self.bind(pos=self._redraw, size=self._redraw)

    # ---------- API ----------
    def set_state(self, state: str):
        if state == self._state:
            return
        self._state = state
        self._target_color = list(STATE_COLOR.get(state, CYAN_DIM))
        # velocidade base por estado
        self._base_speed_mult = {
            STATE_IDLE: 0.6,
            STATE_LISTENING: 1.0,
            STATE_RECORDING: 1.2,
            STATE_TRANSCRIBING: 2.5,
            STATE_THINKING: 3.5,
            STATE_SPEAKING: 1.3,
            STATE_ERROR: 0.0,
            STATE_CALIBRATING: 1.5,
        }.get(state, 1.0)
        # reset timer em alguns estados
        if state in (STATE_RECORDING, STATE_LISTENING):
            self._turn_started_at = time.time()
        elif state in (STATE_IDLE, STATE_ERROR):
            self._turn_started_at = None

    def set_level(self, v: float):
        self._level.set_target(max(0.0, min(1.0, float(v))))

    # ---------- loop ----------
    def _tick(self, dt):
        self._phase = (self._phase + dt) % 10
        self._level.tick(dt)
        # interp de cor
        for i in range(4):
            self._current_color[i] += (self._target_color[i] - self._current_color[i]) * min(1.0, dt * 6)
        # girar anéis
        for i, s in enumerate(self._ring_speeds):
            self._ring_angles[i] = (self._ring_angles[i] + s * self._base_speed_mult * dt) % (2 * math.pi)
        self._redraw()

    # ---------- desenho ----------
    def _redraw(self, *_):
        self.canvas.clear()
        if self.width < 40 or self.height < 40:
            return
        cx, cy = self.center_x, self.center_y
        r_outer = min(self.width, self.height) / 2 - 16
        r_mid = r_outer * 0.72
        r_inner = r_outer * 0.48
        r_core = r_outer * 0.28
        cr, cg, cb, _ = self._current_color
        lvl = self._level.value

        # core "respira": radius oscila com nível + sine
        breath = 0.85 + 0.15 * math.sin(self._phase * 2 * math.pi * 0.5)
        core_r = r_core * (0.7 + 0.5 * lvl) * breath

        with self.canvas:
            # ---- Glow externo ----
            glow_steps = 6
            for i in range(glow_steps, 0, -1):
                alpha = 0.04 * i / glow_steps * (0.4 + 0.6 * lvl)
                Color(cr, cg, cb, alpha)
                rr = r_outer + i * 8
                Ellipse(pos=(cx - rr, cy - rr), size=(rr * 2, rr * 2))

            # ---- Anel externo com ticks ----
            self._draw_ring(cx, cy, r_outer, n_ticks=24, angle=self._ring_angles[0],
                            color=(cr, cg, cb, 0.75), length=10, width=1.2)

            # ---- Anel médio ----
            self._draw_ring(cx, cy, r_mid, n_ticks=18, angle=self._ring_angles[1],
                            color=(cr, cg, cb, 0.55), length=7, width=1)

            # ---- Anel interno ----
            self._draw_ring(cx, cy, r_inner, n_ticks=12, angle=self._ring_angles[2],
                            color=(cr, cg, cb, 0.45), length=5, width=1)

            # ---- Arco contínuo decorativo ao redor do anel externo ----
            Color(cr, cg, cb, 0.5)
            Line(circle=(cx, cy, r_outer), width=1)
            Color(cr, cg, cb, 0.25)
            Line(circle=(cx, cy, r_mid), width=1)

            # ---- Core (esfera central) ----
            # glow
            for i in range(5, 0, -1):
                a = 0.08 * (0.5 + 0.5 * lvl)
                Color(cr, cg, cb, a)
                rr = core_r + i * 4
                Ellipse(pos=(cx - rr, cy - rr), size=(rr * 2, rr * 2))
            # bola principal (um pouco mais clara que a cor atual)
            Color(min(1.0, cr + 0.2), min(1.0, cg + 0.2), min(1.0, cb + 0.2), 0.95)
            Ellipse(pos=(cx - core_r, cy - core_r), size=(core_r * 2, core_r * 2))
            # highlight
            Color(1, 1, 1, 0.35 * (0.5 + 0.5 * lvl))
            hl_r = core_r * 0.45
            Ellipse(pos=(cx - hl_r + core_r * 0.2, cy - hl_r + core_r * 0.2),
                    size=(hl_r * 2, hl_r * 2))

            # ---- Texto do estado abaixo ----
            label_text = STATE_LABELS.get(self._state, self._state.upper())
            lbl = CoreLabel(text=label_text, font_size=FS_H2,
                            color=(cr, cg, cb, 1),
                            font_name=FONT_DISPLAY if FONT_DISPLAY else "Roboto",
                            bold=True)
            lbl.refresh()
            ltex = lbl.texture
            lw, lh = ltex.size
            ly = self.y + 20
            # linha decorativa
            Color(cr, cg, cb, 0.6)
            Line(points=[cx - 40, ly + lh + 4, cx + 40, ly + lh + 4], width=1)
            Color(cr, cg, cb, 1)
            from kivy.graphics import Rectangle
            Rectangle(texture=ltex, pos=(cx - lw / 2, ly), size=(lw, lh))

            # timer
            if self._turn_started_at:
                elapsed = int(time.time() - self._turn_started_at)
                m, s = divmod(elapsed, 60)
                h, m = divmod(m, 60)
                tstr = f"{h:02d}:{m:02d}:{s:02d}"
            else:
                tstr = "00:00:00"
            tlbl = CoreLabel(text=tstr, font_size=FS_SMALL,
                             color=(TEXT_MUTED[0], TEXT_MUTED[1], TEXT_MUTED[2], 1),
                             font_name=FONT_MONO if FONT_MONO else "RobotoMono")
            tlbl.refresh()
            ttex = tlbl.texture
            tw, th = ttex.size
            Color(TEXT_MUTED[0], TEXT_MUTED[1], TEXT_MUTED[2], 1)
            Rectangle(texture=ttex, pos=(cx - tw / 2, self.y + 4), size=(tw, th))

    def _draw_ring(self, cx, cy, r, n_ticks, angle, color, length, width):
        Color(*color)
        step = 2 * math.pi / n_ticks
        for i in range(n_ticks):
            a = angle + i * step
            # 2 ticks a cada 3 estações: alguns mais compridos pra variar
            l = length * (1.6 if i % 4 == 0 else 1.0)
            x1 = cx + math.cos(a) * r
            y1 = cy + math.sin(a) * r
            x2 = cx + math.cos(a) * (r + l)
            y2 = cy + math.sin(a) * (r + l)
            Line(points=[x1, y1, x2, y2], width=width)
