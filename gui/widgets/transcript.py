"""
TranscriptPanel: painel de conversa estilo terminal JARVIS,
com typewriter effect, timestamps e marcador lateral colorido.
"""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field

from kivy.clock import Clock
from kivy.graphics import Color, Line, Rectangle
from kivy.uix.widget import Widget
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.label import Label

from ..theme import (
    CYAN, CYAN_DIM, AMBER, TEXT, TEXT_DIM, TEXT_MUTED,
    BG_PANEL, BG_PANEL_HI, FONT_MONO, FONT_DISPLAY, FS_BODY, FS_SMALL, FS_TINY,
)


@dataclass
class Turn:
    speaker: str                # "USER" or "JARVIS"
    text_full: str
    ts: str = field(default_factory=lambda: time.strftime("%H:%M:%S"))
    text_shown: str = ""        # texto gradualmente revelado (typewriter)
    done: bool = False


class TranscriptPanel(BoxLayout):
    """Painel com borda ciano + scroll de turnos."""

    CHARS_PER_FRAME = 3

    def __init__(self, **kw):
        super().__init__(orientation="vertical", **kw)
        self.padding = (12, 10, 12, 10)
        self.spacing = 4
        self.size_hint = kw.get("size_hint", (1, 1))

        self._turns: list[Turn] = []
        self._typewriter_active = False

        # Header "TRANSCRIPT"
        header = BoxLayout(orientation="horizontal", size_hint=(1, None), height=20)
        self._header_label = Label(
            text="[b]▎ TRANSCRIPT[/b]",
            markup=True,
            color=CYAN_DIM,
            font_size=FS_SMALL,
            font_name=FONT_DISPLAY if FONT_DISPLAY else "Roboto",
            halign="left", valign="middle",
            size_hint=(1, 1),
        )
        self._header_label.bind(size=lambda *a: setattr(self._header_label, "text_size", self._header_label.size))
        header.add_widget(self._header_label)
        self.add_widget(header)

        # Scrollable text output
        self._scroll = ScrollView(size_hint=(1, 1), do_scroll_x=False)
        self._output = TextInput(
            text="", readonly=True,
            background_color=(0, 0, 0, 0),
            foreground_color=TEXT,
            cursor_color=CYAN,
            font_size=FS_BODY,
            font_name=FONT_MONO if FONT_MONO else "RobotoMono",
            size_hint=(1, None),
            padding=(0, 4, 0, 4),
        )
        self._output.bind(minimum_height=self._output.setter("height"))
        self._scroll.add_widget(self._output)
        self.add_widget(self._scroll)

        # fundo e borda (desenhar após o layout saber tamanho)
        self.bind(pos=self._redraw_bg, size=self._redraw_bg)
        Clock.schedule_interval(self._typewriter_tick, 1 / 30)

    def _redraw_bg(self, *_):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(BG_PANEL[0], BG_PANEL[1], BG_PANEL[2], 0.85)
            Rectangle(pos=self.pos, size=self.size)
            # borda stroke ciano
            Color(CYAN_DIM[0], CYAN_DIM[1], CYAN_DIM[2], 0.6)
            Line(rectangle=(self.x + 0.5, self.y + 0.5,
                            self.width - 1, self.height - 1), width=1)
            # chamfer canto top-right (decorativo)
            c = 14
            Color(CYAN[0], CYAN[1], CYAN[2], 0.7)
            Line(points=[self.right - c, self.top, self.right, self.top - c], width=1.5)

    # ---------- API pública ----------
    def add_user(self, text: str):
        self._turns.append(Turn(speaker="USER", text_full=text))
        self._refresh()

    def add_assistant(self, text: str):
        self._turns.append(Turn(speaker="JARVIS", text_full=text))
        self._refresh()

    def add_system(self, text: str):
        self._turns.append(Turn(speaker="SYS", text_full=text, done=True, text_shown=text))
        self._refresh()

    def clear(self):
        self._turns.clear()
        self._output.text = ""

    # ---------- interno ----------
    def _typewriter_tick(self, dt):
        """Avança revelação dos turnos não completos."""
        changed = False
        for t in self._turns:
            if not t.done:
                if len(t.text_shown) < len(t.text_full):
                    t.text_shown = t.text_full[: len(t.text_shown) + self.CHARS_PER_FRAME]
                    changed = True
                else:
                    t.done = True
                    changed = True
        if changed:
            self._refresh()

    def _refresh(self):
        lines = []
        for t in self._turns:
            if t.speaker == "USER":
                prefix_color = "[color=38f0ff]"
                prefix = "▎ USER"
            elif t.speaker == "JARVIS":
                prefix_color = "[color=ffb400]"
                prefix = "▎ J.A.R.V.I.S"
            else:
                prefix_color = "[color=5a7a8c]"
                prefix = "▎ SYS"
            # Linha header com timestamp
            lines.append(f"[color=5a7a8c][{t.ts}][/color] {prefix_color}{prefix}[/color]")
            # linhas de texto, indentadas
            body = t.text_shown if not t.done else t.text_full
            for ln in body.split("\n"):
                lines.append(f"  [color=cfe8f5]{ln}[/color]")
            # cursor piscando se não done
            if not t.done and (int(time.time() * 2) % 2 == 0):
                lines[-1] = lines[-1][:-8] + "▌" + "[/color]"
            lines.append("")

        # TextInput não suporta markup, então strippamos os tags, mas ainda assim é legível.
        # Pra efeito visual real faríamos labels individuais; aqui priorizamos simplicidade.
        plain = []
        for line in lines:
            # remove tags [color=xxx] e [/color]
            import re
            clean = re.sub(r"\[/?color[^\]]*\]", "", line)
            plain.append(clean)
        self._output.text = "\n".join(plain)
        # auto-scroll ao fim
        Clock.schedule_once(lambda dt: setattr(self._scroll, "scroll_y", 0), 0)
