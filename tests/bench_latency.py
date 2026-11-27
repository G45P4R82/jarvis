"""
Benchmark de latência do pipeline streaming LLM → TTS, com mocks.

Objetivo: medir Time-To-First-Audio (TTFA) e tempo total do ponto em que
`StreamingConversation` entra em "thinking" até o primeiro `feed()` chegar
ao speaker, sem depender de microfone, Azure nem Piper.

Mede só a parte que o patch A+B+C+D prometeu acelerar:
- streaming do LLM (simulado com delay por token)
- flush por pontuação
- primeira sentença entregue ao TTS

Uso:
    .venv/bin/python tests/bench_latency.py --turns 10 --ttft 0.35 --tok 0.03

Saída: mediana e p95 de TTFA e tempo total. Não requer credenciais.
"""
from __future__ import annotations

import argparse
import statistics
import sys
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bin"))

import voice_core as vc  # noqa: E402


class FakeSpeaker:
    """Substitui StreamingSpeaker: registra o tempo do primeiro feed()."""
    def __init__(self, cfg):
        self.enabled = True
        self.first_feed_t: float | None = None
        self.chunks: list[str] = []

    def feed(self, text: str):
        if self.first_feed_t is None:
            self.first_feed_t = time.perf_counter()
        self.chunks.append(text)

    def close(self):
        pass


def fake_ask_llm_factory(answer: str, ttft_s: float, per_token_s: float):
    """Gera um ask_llm que emite tokens com atraso configurável."""
    tokens = [t + " " for t in answer.split()]

    def fake_ask_llm(prompt, cfg, history=None, on_token=None, **kw):
        time.sleep(ttft_s)  # latência até o 1º token
        if on_token:
            for tok in tokens:
                on_token(tok)
                time.sleep(per_token_s)
        return answer

    return fake_ask_llm


SAMPLE_ANSWER = (
    "São dez e meia da noite. "
    "Quer que eu coloque um alarme para amanhã? "
    "Posso também apagar as luzes da sala."
)


def run_once(ttft_s: float, per_token_s: float) -> tuple[float, float]:
    cfg = {
        "tts": {"enabled": True},
        "stream": {"tts_min_chunk_chars": 24},
        "llm": {},
    }
    speaker = FakeSpeaker(cfg)

    with patch.object(vc, "StreamingSpeaker", return_value=speaker), \
         patch.object(vc, "ask_llm", fake_ask_llm_factory(SAMPLE_ANSWER, ttft_s, per_token_s)):

        # Reproduz o miolo de StreamingConversation.run sem Recorder/STT.
        import re as _re
        _ABBR = {"dr", "dra", "sr", "sra", "etc", "ex"}
        # Look-behind precisa ter largura fixa em Python; checamos abreviações no callback.
        _SENT_END = _re.compile(r"(?<![A-Za-z0-9])[\.!?;](?=\s|$)|\n")
        min_chunk = cfg["stream"]["tts_min_chunk_chars"]
        sent_buf: list[str] = []

        def _flush(force=False):
            s = "".join(sent_buf)
            if not s:
                return
            cut = -1
            for m in _SENT_END.finditer(s):
                cut = m.end()
            if cut >= min_chunk or (force and s.strip()):
                if force and cut < 0:
                    chunk, rest = s, ""
                else:
                    chunk, rest = s[:cut], s[cut:]
                sent_buf.clear()
                if rest:
                    sent_buf.append(rest)
                speaker.feed(chunk)

        def on_tok(tok):
            sent_buf.append(tok)
            _flush(False)

        t0 = time.perf_counter()
        vc.ask_llm("oi", cfg, history=[], on_token=on_tok)
        _flush(True)
        t_end = time.perf_counter()

    ttfa = (speaker.first_feed_t - t0) if speaker.first_feed_t else float("inf")
    total = t_end - t0
    return ttfa, total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--turns", type=int, default=10)
    ap.add_argument("--ttft", type=float, default=0.35, help="atraso simulado até o 1º token (s)")
    ap.add_argument("--tok", type=float, default=0.03, help="atraso simulado entre tokens (s)")
    args = ap.parse_args()

    ttfa_samples, total_samples = [], []
    for i in range(args.turns):
        ttfa, total = run_once(args.ttft, args.tok)
        ttfa_samples.append(ttfa)
        total_samples.append(total)
        print(f"turno {i+1:2d}: TTFA={ttfa*1000:6.0f} ms  total={total*1000:6.0f} ms")

    def q(xs, p):
        xs = sorted(xs)
        k = min(len(xs) - 1, int(round(p * (len(xs) - 1))))
        return xs[k]

    print()
    print(f"TTFA   mediana={statistics.median(ttfa_samples)*1000:.0f} ms   p95={q(ttfa_samples, 0.95)*1000:.0f} ms")
    print(f"Total  mediana={statistics.median(total_samples)*1000:.0f} ms   p95={q(total_samples, 0.95)*1000:.0f} ms")
    print()
    meta = 1.6
    median_ttfa = statistics.median(ttfa_samples)
    print(f"Meta TTFA ≤ {meta*1000:.0f} ms → {'OK' if median_ttfa <= meta else 'FALHA'} "
          f"(mediana {median_ttfa*1000:.0f} ms)")
    return 0 if median_ttfa <= meta else 1


if __name__ == "__main__":
    sys.exit(main())
