"""
Testes de integração em memória do laço hands-free (StreamingConversation.run).

Não exercita mic, LLM, Piper nem aplay: Recorder, Transcriber, ask_llm e
StreamingSpeaker são substituídos por fakes.

Cobre o requisito central do MVP:
- 10 turnos seguidos sem clique.
- Turno sem voz NÃO encerra o laço (hands-free contínuo).
- stop-word encerra o laço com despedida.
- Erro do LLM não derruba a sessão: volta a ouvir no próximo turno.
"""
import threading
from unittest.mock import patch
import pytest
import voice_core as vc


class FakeRec:
    """Substitui Recorder. Entrega resultados roteirizados por turno."""
    def __init__(self, cfg):
        self.calls = 0

    def set_script(self, script):
        # script: lista de (texto, wav_bytes, duration)
        self.script = list(script)

    def record_vad(self, stop_flag_path, on_level=None, on_state=None):
        self.calls += 1
        if not self.script:
            return vc.RecordResult(wav_bytes=b"", duration_s=0.0, samplerate=16000)
        text, wav, dur = self.script.pop(0)
        self._last_text = text
        return vc.RecordResult(wav_bytes=wav, duration_s=dur, samplerate=16000)


class FakeSTT:
    def __init__(self, rec_ref):
        self.rec = rec_ref

    def transcribe(self, wav_bytes):
        if not wav_bytes:
            return ""
        return getattr(self.rec, "_last_text", "")


class FakeSpeaker:
    def __init__(self, cfg):
        self.enabled = bool((cfg.get("tts") or {}).get("enabled"))
        self.fed = []

    def feed(self, s):
        self.fed.append(s)

    def close(self):
        pass


def _make_conv(stt, stop_event=None, tts_enabled=False, stop_words=None):
    cfg = {
        "tts": {"enabled": tts_enabled},
        "stream": {
            "stop_words": stop_words or ["tchau", "parar"],
            "turn_gap_s": 0.0,
            "tts_min_chunk_chars": 24,
            "keep_context": True,
            "max_history_turns": 10,
        },
        "llm": {},
    }
    return vc.StreamingConversation(cfg=cfg, stt=stt, stop_event=stop_event)


def _patched_run(conv, rec, ask_llm_side_effect):
    with patch("voice_core.Recorder", return_value=rec), \
         patch("voice_core.ask_llm", side_effect=ask_llm_side_effect), \
         patch("voice_core.StreamingSpeaker", FakeSpeaker), \
         patch("voice_core.speak", lambda *a, **k: None):
        conv.run()


def test_ten_turns_without_click():
    rec = FakeRec(cfg={})
    script = [(f"pergunta {i}", b"xxx", 1.0) for i in range(10)]
    rec.set_script(script)

    stop = threading.Event()
    stt = FakeSTT(rec)
    conv = _make_conv(stt, stop_event=stop)

    answers = []
    def fake_llm(prompt, cfg, history=None, on_token=None, **kw):
        answers.append(prompt)
        # após o 10º turno, pára o loop
        if len(answers) >= 10:
            stop.set()
        return f"resposta {len(answers)}"

    _patched_run(conv, rec, fake_llm)

    assert len(answers) == 10, f"deveria responder 10 turnos, respondeu {len(answers)}"
    assert conv.history[-1]["content"] == "resposta 10"


def test_silent_turn_does_not_end_loop():
    rec = FakeRec(cfg={})
    # turno 1: silêncio (sem voz) → não deve encerrar
    # turno 2: fala real → responde → pára
    rec.set_script([
        ("", b"", 0.0),
        ("oi", b"xxx", 1.0),
    ])
    stop = threading.Event()
    stt = FakeSTT(rec)
    conv = _make_conv(stt, stop_event=stop)

    called = []
    def fake_llm(prompt, cfg, history=None, on_token=None, **kw):
        called.append(prompt)
        stop.set()
        return "oi de volta"

    _patched_run(conv, rec, fake_llm)

    assert called == ["oi"], "turno silencioso não pode derrubar o laço"
    assert rec.calls >= 2


def test_stop_word_ends_session():
    rec = FakeRec(cfg={})
    rec.set_script([("tchau", b"xxx", 1.0), ("não deveria chegar", b"xxx", 1.0)])
    stt = FakeSTT(rec)
    conv = _make_conv(stt)

    called = []
    def fake_llm(prompt, cfg, history=None, on_token=None, **kw):
        called.append(prompt)
        return "nunca"

    _patched_run(conv, rec, fake_llm)

    # stop-word deve encerrar antes de chamar o LLM
    assert called == []
    assert rec.calls == 1


def test_llm_error_does_not_kill_session():
    rec = FakeRec(cfg={})
    rec.set_script([("pergunta 1", b"x", 1.0), ("pergunta 2", b"x", 1.0)])
    stop = threading.Event()
    stt = FakeSTT(rec)
    conv = _make_conv(stt, stop_event=stop)

    state = {"n": 0}
    def flaky_llm(prompt, cfg, history=None, on_token=None, **kw):
        state["n"] += 1
        if state["n"] == 1:
            raise RuntimeError("503 do Azure")
        stop.set()
        return "ok depois do erro"

    _patched_run(conv, rec, flaky_llm)

    assert state["n"] == 2, "sessão deveria continuar e tentar o 2º turno"
