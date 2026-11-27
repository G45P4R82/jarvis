"""
Unitários + fronteira do helper de corte de sentença (nível de módulo).
Cobre: pontuação, abreviações pt-br, decimais, newline, sem pontuação.
"""
import voice_core as vc


def test_cut_on_period():
    s = "Olá mundo. "
    assert vc.find_sentence_cut(s) == len("Olá mundo.")


def test_cut_on_question():
    s = "Que horas são? "
    assert vc.find_sentence_cut(s) == len("Que horas são?")


def test_no_cut_without_punct():
    assert vc.find_sentence_cut("ainda falando sem fim") == -1


def test_cut_on_newline():
    s = "linha um\nlinha dois"
    assert vc.find_sentence_cut(s) == len("linha um\n")


def test_no_cut_on_decimal():
    s = "pi é 3.14 aproximadamente"
    assert vc.find_sentence_cut(s) == -1


def test_no_cut_on_abbr_dr():
    s = "Dr. Silva está aqui"
    assert vc.find_sentence_cut(s) == -1


def test_no_cut_on_abbr_etc():
    s = "maçã, pera, uva, etc. e outros"
    assert vc.find_sentence_cut(s) == -1


def test_cut_after_abbr_still_takes_later_period():
    s = "Dr. Silva chegou. "
    # ignora o ponto de Dr., corta no segundo.
    assert vc.find_sentence_cut(s) == len("Dr. Silva chegou.")


def test_multiple_sentences_returns_last_cut():
    s = "Primeira. Segunda! Terceira? "
    assert vc.find_sentence_cut(s) == len("Primeira. Segunda! Terceira?")


def test_semicolon_cuts():
    s = "parte um; parte dois"
    assert vc.find_sentence_cut(s) == len("parte um;")


def test_empty_string():
    assert vc.find_sentence_cut("") == -1


def test_only_whitespace():
    assert vc.find_sentence_cut("   ") == -1
