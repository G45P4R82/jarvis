# 📑 Diário de Bordo - J.A.R.V.I.S

---

## 📅 Data: 27 de Novembro de 2026

### 📝 Resumo Executivo das Atividades do Dia

Concluímos a base de QA e os ajustes principais da experiência conversacional
hands-free do MVP. O fluxo padrão passou a iniciar uma conversa contínua com um
único acionamento, mantendo o ciclo ouvir → transcrever → responder → falar →
ouvir novamente.

---

### 🗣️ 1. Experiência Conversacional

* **Modo padrão:** `voice-stream` passou a ser o fluxo principal do atalho
  `Shift+F2`.
* **Modo manual:** `voice-ask` permanece disponível para perguntas isoladas.
* **Streaming:** o LLM envia tokens progressivamente e o Piper começa a falar
  na primeira sentença, sem esperar a resposta completa.
* **Continuidade:** silêncio sem fala não encerra imediatamente a sessão; após
  cada resposta o sistema retorna ao estado de escuta.
* **Encerramento:** palavras como “tchau” e “parar”, Ctrl+C e o stop encerram
  a sessão.

---

### ⚙️ 2. Correções Técnicas

* Removido o regex de look-behind variável que falhava apenas em runtime no
  Python 3.12.
* Criada a função testável `find_sentence_cut()` para separar sentenças sem
  quebrar abreviações ou números decimais.
* Corrigido o timeout do `tools/runner.py` para não bloquear o loop de voz
  enquanto uma tool lenta termina.
* Mantido o fallback para TTS legado quando o Piper streaming não está
  disponível.
* VAD configurado com calibração de 0,25 s e hangover de 0,45 s.

---

### 🧪 3. QA Automatizado

* Criados testes de:
  * streaming SSE do OpenAI/Azure;
  * flush de sentenças e casos de fronteira;
  * stop-words;
  * `StreamingSpeaker`;
  * ciclo hands-free de 10 turnos;
  * silêncio, erro do LLM e resposta vazia;
  * `tools/runner.py`, timeout, exceções e callbacks;
  * regressão do regex inválido.
* Criados `pytest.ini` e `tests/conftest.py`.
* Teste Azure marcado como `live` e protegido por `importorskip`, para não
  bloquear a suíte padrão quando não houver credencial ou SDK.
* Resultado verificado:

```text
51 passed, 1 skipped in 2.23s
```

---

### 📏 4. Benchmark e Validação

* Criado `bin/voice-bench` para medir STT, TTFT, primeiro áudio e duração
  total.
* Criado `tests/bench_latency.py` para benchmark determinístico com mocks.
* Benchmark sintético com TTFT de 350 ms apresentou TTFA mediano aproximado de
  743 ms, abaixo da meta de 1,6 s.
* Criado `tests/E2E_CHECKLIST.md` para validação no hardware real.
* Criado `tests/README_QA.md` com instruções, dados necessários e pendências.

---

### 📚 5. Documentação e Instalação

* README atualizado para explicar o modo contínuo como padrão.
* Instalador atualizado para configurar `Shift+F2` com `voice-stream`.
* GUI identifica o modo isolado como `ASK (manual)`.

---

### ✅ 6. Status

* Suíte automatizada: **verde**.
* Benchmark sintético: **aprovado**.
* Compilação/importação: **aprovada**.
* E2E com microfone, Azure, Whisper, Piper e áudio real: **pendente**.
* Corpus de VAD com WAVs reais: **pendente**.
* Benchmark do deployment Azure no hardware do cliente: **pendente**.
* MVP ainda não deve ser apresentado como pronto antes da validação real.

---

*Diário de bordo atualizado com as atividades verificadas do dia.*
