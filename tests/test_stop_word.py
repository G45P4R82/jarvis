"""
Unitários de StreamingConversation._stop_word_hit.
Cobertura: match exato, case-insensitive, pontuação final, substring e vazio.
"""
import voice_core as vc


def _conv(stop_words):
    cfg = {"stream": {"stop_words": stop_words}}
    return vc.StreamingConversation(cfg=cfg, stt=None)


def test_hit_exact():
    assert _conv(["tchau", "parar"])._stop_word_hit("tchau") is True


def test_hit_case_insensitive():
    assert _conv(["tchau"])._stop_word_hit("TCHAU") is True


def test_hit_with_trailing_punctuation():
    assert _conv(["parar"])._stop_word_hit("parar!") is True


def test_hit_as_substring_of_sentence():
    # match por `in` → "tchau amigo" bate em "tchau"
    assert _conv(["tchau"])._stop_word_hit("tchau amigo") is True


def test_no_hit_on_unrelated():
    assert _conv(["tchau", "parar"])._stop_word_hit("que horas são") is False


def test_no_hit_on_empty_text():
    assert _conv(["tchau"])._stop_word_hit("") is False


def test_no_stop_words_never_hits():
    assert _conv([])._stop_word_hit("tchau") is False
