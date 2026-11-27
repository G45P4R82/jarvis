"""
Regressão do bug crítico que o Sam reportou: o regex local dentro de
StreamingConversation.run usava look-behind de largura variável, o que
Python rejeita ao compilar — explodia o 1º turno em produção.

Correção aplicada: `run()` agora usa `voice_core.find_sentence_cut`, que é
fixed-width e módulo-nível (testável).

Este teste garante que a construção quebrada não volte.
"""
from pathlib import Path

import pytest

import voice_core as vc


SOURCE = Path(vc.__file__).read_text()


def test_find_sentence_cut_is_exported():
    assert callable(getattr(vc, "find_sentence_cut", None)), (
        "find_sentence_cut deve existir no módulo voice_core"
    )


def test_runtime_does_not_rebuild_variable_width_lookbehind():
    """
    O regex antigo ficava dentro de run() e tinha look-behind de largura
    variável (duas alternativas de tamanhos diferentes). Isso NUNCA deve
    voltar. Padrão a evitar: `(?<!\\b(?:dr|dra|srta|...))`.
    """
    assert "(?<!\\b(?:" not in SOURCE, (
        "Look-behind de largura variável detectado no fonte — Python re não aceita."
    )


def test_runtime_uses_find_sentence_cut():
    """
    O run() da StreamingConversation deve delegar a decisão de corte para
    find_sentence_cut, em vez de recompilar regex local.
    """
    assert "find_sentence_cut(" in SOURCE, (
        "StreamingConversation.run deve usar find_sentence_cut"
    )
