"""
Helpers de animação: easing, interpolação, lerp de cores.
"""
from __future__ import annotations

import math


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * max(0.0, min(1.0, t))


def lerp_color(c1, c2, t: float):
    return tuple(lerp(c1[i], c2[i], t) for i in range(4))


def ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 0.5 * (1 - math.cos(math.pi * t))


def ease_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def pulse(phase: float, freq_hz: float = 1.0, min_v: float = 0.4, max_v: float = 1.0) -> float:
    """Oscilação sinusoidal entre min_v e max_v."""
    s = 0.5 + 0.5 * math.sin(phase * 2 * math.pi * freq_hz)
    return min_v + (max_v - min_v) * s


class SmoothValue:
    """Valor que persegue um target com easing exponencial. Útil para níveis de áudio."""
    def __init__(self, initial: float = 0.0, speed: float = 10.0):
        self.value = float(initial)
        self.target = float(initial)
        self.speed = float(speed)

    def set_target(self, t: float):
        self.target = float(t)

    def tick(self, dt: float):
        k = 1 - math.exp(-self.speed * dt)
        self.value += (self.target - self.value) * k
        return self.value
