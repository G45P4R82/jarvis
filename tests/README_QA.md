# Pasta de QA

Artefatos para validar a experiência conversacional hands-free do MVP.

## O que tem aqui

- `E2E_CHECKLIST.md` — roteiro manual para validar `voice-stream` no hardware
  do cliente: hands-free, latência, encerramento, falhas, áudio, VAD.
- `bench_latency.py` — benchmark reproduzível de TTFA (time-to-first-audio)
  com mocks. Não precisa de mic, Azure nem Piper. Serve para travar a meta de
  1,6 s em CI, independente de hardware.
- `corpus_vad/` — (a criar) corpus de regressão do VAD. Estrutura esperada:
  ```
  corpus_vad/
    frase_curta_quieto.wav      → esperado: 1 turno, texto não-vazio
    frase_com_pausa.wav         → esperado: 1 turno (não quebra na pausa)
    ruido_ventilador.wav        → esperado: 0 turnos
    tv_fundo_baixa.wav          → esperado: 0 turnos
    manifest.json               → rótulos esperados
  ```
  Alimentar `Recorder.record_vad` com o WAV e conferir contra o manifest.

## Como rodar o benchmark de latência

```bash
cd /home/juan/Homelab/jarvis
.venv/bin/python tests/bench_latency.py --turns 10 --ttft 0.35 --tok 0.03
```

Ajuste `--ttft` com o TTFT real medido do provider (ex.: 0.6 s para gpt-4o-mini
em região distante) para prever o pior caso.

## O que falta (para QA fechar o MVP)

1. Rodar `E2E_CHECKLIST.md` na máquina do cliente com mic real.
2. Gravar 10–20 WAVs em `corpus_vad/` e escrever o runner `test_vad_corpus.py`.
3. Suíte `pytest` que cubra:
   - `tools/runner.py`: timeout, JSON inválido, exceção da tool.
   - fallback do Piper quando a voz some.
   - `ask_llm` com resposta vazia e com erro HTTP.
   - stop-word e Ctrl+C no meio da fala.
4. CI que rode `bench_latency.py` e trave regressão de TTFA.
