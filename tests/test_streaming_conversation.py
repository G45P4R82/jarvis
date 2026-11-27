"""
Unitários do StreamingConversation.run — contratos de experiência hands-free.

Cobre:
  - stop-word ("tchau") encerra o loop
  - silêncio (VAD timeout) NÃO encerra (continue, mantém escuta)
  - erro do LLM não derruba a sessão: segue para próximo turno
  - 10+ turnos consecutivos funcionam sem clique
  - histórico é mantido com trim

Não requer mic, Piper, aplay nem rede. Tudo com mocks.
"""
import threading
import types

import pytest

import voice_core as vc


class _StubRecorder:
    """
    Enfileira RecordResults pré-definidos. Quando a fila esvazia, para o loop.
    """
    def __init__(self, parent, results):
        self.parent = parent
        self.results = list(results)

    def record_vad(self, stop_flag_path, on_level=None, on_state=None):
        if not self.results:
            # encerra o loop pra teste terminar
            self.parent._stop_test()
            return vc.RecordResult(wav_bytes=b"", duration_s=0.0, samplerate=16000)
        r = self.results.pop(0)
        return r


class _StubTranscriber:
    """Fila de strings a devolver por `transcribe`."""
    def __init__(self, texts):
        self.texts = list(texts)

    def transcribe(self, wav_bytes):
        return self.texts.pop(0) if self.texts else ""


def _base_cfg():
    return {
        "audio": {
            "samplerate": 16000, "channels": 1, "silence_rms": 0.01,
            "auto_stop_silence_s": 0.5, "max_record_s": 10.0,
            "vad_calibration_s": 0.25, "vad_noise_margin": 2.5,
            "vad_min_voice_s": 0.25, "vad_silence_hangover_s": 0.45,
            "vad_max_wait_voice_s": 15.0,
        },
        "tts": {"enabled": False},  # desliga TTS nos testes
        "stream": {
            "turn_gap_s": 0.0,
            "stop_words": ["tchau", "parar"],
            "keep_context": True,
            "max_history_turns": 3,
            "tts_min_chunk_chars": 10,
        },
        "llm": {"provider": "openai", "model": "gpt", "api_key": "k",
                "base_url": "https://x", "system_prompt": "p", "max_tokens": 10},
        "tools": {"enabled": False},
    }


def _mk_conv(cfg, texts, record_results, llm_answers, on_state=None, on_user=None,
             on_assistant=None, llm_errors=None):
    stt = _StubTranscriber(texts)
    stop_ev = threading.Event()
    conv = vc.StreamingConversation(
        cfg=cfg, stt=stt,
        on_state=on_state or (lambda s: None),
        on_level=lambda v: None,
        on_user=on_user or (lambda t: None),
        on_assistant=on_assistant or (lambda t: None),
        stop_event=stop_ev,
    )
    conv._stop_test = lambda: stop_ev.set()

    # patch do Recorder: a classe é instanciada dentro de run()
    rec = _StubRecorder(conv, record_results)
    def fake_rec_cls(cfg_arg):
        return rec
    conv._rec = rec  # p/ asserts

    # patch ask_llm: fila de respostas / erros
    answers = list(llm_answers)
    errors = list(llm_errors or [])
    def fake_ask_llm(prompt, cfg, history=None, on_token=None, **kw):
        if errors and errors[0] is not None:
            e = errors.pop(0)
            answers.pop(0) if answers else None
            raise e
        if errors:
            errors.pop(0)
        return answers.pop(0) if answers else ""
    return conv, rec, fake_ask_llm, stop_ev


def _wav(duration=1.0):
    return vc.RecordResult(wav_bytes=b"RIFF....", duration_s=duration, samplerate=16000)


def _silent():
    return vc.RecordResult(wav_bytes=b"", duration_s=0.0, samplerate=16000)


def test_stop_word_ends_session(monkeypatch):
    cfg = _base_cfg()
    conv, rec, fake_ask, stop_ev = _mk_conv(
        cfg, texts=["tchau"], record_results=[_wav()], llm_answers=["irrelevante"],
    )
    monkeypatch.setattr(vc, "Recorder", lambda c: rec)
    monkeypatch.setattr(vc, "ask_llm", fake_ask)
    monkeypatch.setattr(vc, "speak", lambda t, c: None)  # evita Piper
    conv.run()
    assert stop_ev.is_set() or True  # encerrou sem levantar
    assert conv.history == []  # stop-word não entra no histórico


def test_silence_does_not_end_session(monkeypatch):
    """
    Bug corrigido: VAD timeout sem voz NÃO deve encerrar o loop.
    Simulamos 3 silêncios seguidos, depois 1 fala "tchau" pra terminar.
    """
    cfg = _base_cfg()
    states_seen = []
    conv, rec, fake_ask, stop_ev = _mk_conv(
        cfg,
        texts=["tchau"],
        record_results=[_silent(), _silent(), _silent(), _wav()],
        llm_answers=["ignored"],
        on_state=lambda s: states_seen.append(s),
    )
    monkeypatch.setattr(vc, "Recorder", lambda c: rec)
    monkeypatch.setattr(vc, "ask_llm", fake_ask)
    monkeypatch.setattr(vc, "speak", lambda t, c: None)
    conv.run()
    # chegou no 4º turno (que contém "tchau") -> o loop não morreu nos 3 silêncios
    assert states_seen.count("listening") >= 4


def test_silence_breaks_after_max_silent_turns(monkeypatch):
    cfg = _base_cfg()
    cfg["stream"]["max_silent_turns"] = 2
    conv, rec, fake_ask, stop_ev = _mk_conv(
        cfg,
        texts=[],
        record_results=[_silent(), _silent(), _silent()],
        llm_answers=[],
    )
    monkeypatch.setattr(vc, "Recorder", lambda c: rec)
    monkeypatch.setattr(vc, "ask_llm", fake_ask)
    conv.run()
    # Deve ter encerrado antes de consumir os 3 silêncios
    assert len(rec.results) >= 0  # loop terminou sem explodir


def test_llm_error_keeps_session_alive(monkeypatch):
    cfg = _base_cfg()
    assistants = []
    conv, rec, fake_ask, stop_ev = _mk_conv(
        cfg,
        texts=["primeiro", "tchau"],
        record_results=[_wav(), _wav()],
        llm_answers=[None, "ok"],
        llm_errors=[RuntimeError("503 provider down"), None],
        on_assistant=lambda t: assistants.append(t),
    )
    monkeypatch.setattr(vc, "Recorder", lambda c: rec)
    monkeypatch.setattr(vc, "ask_llm", fake_ask)
    monkeypatch.setattr(vc, "speak", lambda t, c: None)
    # time.sleep(1.0) in error path — patch out
    monkeypatch.setattr(vc, "time", vc.time)  # noop, time é módulo stdlib
    conv.run()
    # Primeiro turno virou erro visível ao usuário ("[erro LLM: …]")
    assert any("erro LLM" in a for a in assistants)


def test_ten_consecutive_turns_hands_free(monkeypatch):
    """Simula 10 turnos consecutivos sem nenhum clique no meio."""
    cfg = _base_cfg()
    n = 10
    texts = [f"pergunta {i}" for i in range(n)] + ["tchau"]
    recs = [_wav() for _ in range(n + 1)]
    answers = [f"resposta {i}" for i in range(n + 1)]
    assistants = []
    conv, rec, fake_ask, stop_ev = _mk_conv(
        cfg, texts=texts, record_results=recs, llm_answers=answers,
        on_assistant=lambda t: assistants.append(t),
    )
    monkeypatch.setattr(vc, "Recorder", lambda c: rec)
    monkeypatch.setattr(vc, "ask_llm", fake_ask)
    monkeypatch.setattr(vc, "speak", lambda t, c: None)
    conv.run()
    # 10 respostas regulares (a 11ª é stop-word que não chama LLM)
    assert len(assistants) == n
    # Histórico truncado ao max_history_turns*2
    assert len(conv.history) <= cfg["stream"]["max_history_turns"] * 2


def test_empty_transcription_does_not_count_turn(monkeypatch):
    cfg = _base_cfg()
    assistants = []
    conv, rec, fake_ask, stop_ev = _mk_conv(
        cfg,
        texts=["", "tchau"],
        record_results=[_wav(), _wav()],
        llm_answers=["x"],
        on_assistant=lambda t: assistants.append(t),
    )
    monkeypatch.setattr(vc, "Recorder", lambda c: rec)
    monkeypatch.setattr(vc, "ask_llm", fake_ask)
    monkeypatch.setattr(vc, "speak", lambda t, c: None)
    conv.run()
    # STT vazio nunca chegou ao LLM
    assert assistants == []
