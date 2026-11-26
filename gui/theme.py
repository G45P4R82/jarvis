"""
Tema visual JARVIS para a Voice GUI.
Paleta, fontes e constantes compartilhadas por todos os widgets.
"""
from __future__ import annotations

from pathlib import Path

ASSETS = Path(__file__).resolve().parent.parent / "assets"
FONTS_DIR = ASSETS / "fonts"

# ---------------- Paleta ----------------
# Tudo em (r, g, b, a) 0..1 para o Kivy.
def hex_rgba(h: str, a: float = 1.0):
    h = h.lstrip("#")
    r = int(h[0:2], 16) / 255.0
    g = int(h[2:4], 16) / 255.0
    b = int(h[4:6], 16) / 255.0
    return (r, g, b, a)

# Fundo
BG_DEEP = hex_rgba("#030812")       # fundo profundo quase preto azulado
BG_PANEL = hex_rgba("#071726")      # painéis
BG_PANEL_HI = hex_rgba("#0B2235")   # painéis hover / foco
GRID = hex_rgba("#0C2436", 0.6)     # linhas do grid (alpha aplicado novamente na pintura)

# Primária JARVIS
CYAN = hex_rgba("#38F0FF")
CYAN_SOFT = hex_rgba("#38F0FF", 0.55)
CYAN_DIM = hex_rgba("#1A7A8C")
CYAN_DEEP = hex_rgba("#0E4A58")

# Accent
AMBER = hex_rgba("#FFB400")
AMBER_DIM = hex_rgba("#7A5500")

# Alertas
RED = hex_rgba("#FF4757")
GREEN = hex_rgba("#2DD4BF")

# Texto
TEXT = hex_rgba("#CFE8F5")
TEXT_DIM = hex_rgba("#8CB3C4")
TEXT_MUTED = hex_rgba("#5A7A8C")
TEXT_FAINT = hex_rgba("#2E4A5A")

# ---------------- Fontes ----------------
FONT_DISPLAY = str(FONTS_DIR / "Orbitron.ttf")
FONT_MONO = str(FONTS_DIR / "JetBrainsMono.ttf")

# Fallback automático: se arquivo não existe, usa None (Kivy usa default)
import os
if not os.path.exists(FONT_DISPLAY):
    FONT_DISPLAY = ""
if not os.path.exists(FONT_MONO):
    FONT_MONO = ""


# ---------------- Tamanhos ----------------
FS_H1 = 22
FS_H2 = 16
FS_BODY = 14
FS_SMALL = 11
FS_TINY = 10

# ---------------- Layout ----------------
PAD = 14
GAP = 10
RADIUS = 2   # chanfro dos botões HUD
GRID_SIZE = 40  # tamanho do grid em px


# ---------------- Estados do sistema ----------------
STATE_IDLE = "idle"
STATE_LISTENING = "listening"   # modo stream, aguardando voz
STATE_RECORDING = "recording"   # gravando (ditado/ask/stream)
STATE_TRANSCRIBING = "transcribing"
STATE_THINKING = "thinking"
STATE_SPEAKING = "speaking"
STATE_ERROR = "error"
STATE_CALIBRATING = "calibrating"

STATE_LABELS = {
    STATE_IDLE: "IDLE",
    STATE_LISTENING: "LISTENING",
    STATE_RECORDING: "RECORDING",
    STATE_TRANSCRIBING: "TRANSCRIBING",
    STATE_THINKING: "THINKING",
    STATE_SPEAKING: "SPEAKING",
    STATE_ERROR: "ERROR",
    STATE_CALIBRATING: "CALIBRATING",
}

STATE_COLOR = {
    STATE_IDLE: CYAN_DIM,
    STATE_LISTENING: CYAN,
    STATE_RECORDING: AMBER,
    STATE_TRANSCRIBING: CYAN,
    STATE_THINKING: CYAN,
    STATE_SPEAKING: hex_rgba("#FFE8A0"),  # branco quente
    STATE_ERROR: RED,
    STATE_CALIBRATING: AMBER,
}
