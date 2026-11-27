# Checklist E2E — voice-stream (MVP hands-free)

Objetivo: validar a experiência conversacional prometida, no hardware do cliente,
antes de considerar o MVP aprovado.

Pré-requisitos:
- `.venv` do repo ativo, `pip install -r requirements.txt` ok.
- `config.toml` com provider ativo (`openai_azure`) e credenciais.
- Piper instalado (`python -m piper --help` responde) e voz `cadu-medium` presente.
- Microfone funcional (`arecord -l` lista o device).

Marcar: ✓ passou, ✗ falhou, — não testável agora.

## 1. Boot e primeiro turno
- [ ] `./bin/voice-stream` imprime "Carregando STT…" e chega em "👂 ouvindo…" em < 5 s.
- [ ] Calibração aparece uma única vez (não a cada turno).
- [ ] Logs em `logs/` são escritos.

## 2. Hands-free contínuo (requisito central)
- [ ] 10 turnos consecutivos sem novo clique nem nova execução do script.
- [ ] Após o Jarvis terminar de falar, volta sozinho para "👂 ouvindo…".
- [ ] Silêncio prolongado NÃO encerra o processo (segue escutando).
- [ ] Ao falar depois de 60 s em silêncio, ainda responde normalmente.

## 3. Latência (meta: 1,6 s até primeiro áudio, mediana)
Preencher a tabela com 10 turnos de frase curta ("que horas são?"):

| Turno | Fim-fala → 1º áudio (s) | Fim-fala → fim-resposta (s) | Observação |
|------:|------------------------:|----------------------------:|------------|
| 1     |                         |                             |            |
| …     |                         |                             |            |
| 10    |                         |                             |            |

- Mediana TTFA: ___ s   (meta ≤ 1,6 s)
- p95 TTFA: ___ s        (meta ≤ 2,5 s)

## 4. Encerramento
- [ ] Dizer "tchau" encerra com despedida falada e sai limpo.
- [ ] Dizer "parar" encerra idem.
- [ ] Ctrl+C encerra em < 1 s, sem deixar `aplay` ou `piper` órfãos (`pgrep -a piper; pgrep -a aplay`).

## 5. Falhas e resiliência
- [ ] Desconectar rede durante "pensando": estado vai para "❌ erro", volta a "👂 ouvindo…" no próximo turno (não trava).
- [ ] Remover temporariamente a voz do Piper: cai no fallback `speak()` legado ou avisa erro sem crashar.
- [ ] LLM devolve resposta vazia: não fala nada, volta a ouvir.
- [ ] Tool call no meio da resposta: funciona em modo não-streaming sem travar o loop.

## 6. Qualidade de áudio
- [ ] Sem cortes no início da resposta (primeira sílaba íntegra).
- [ ] Sem underrun audível em respostas longas (> 3 sentenças).
- [ ] Se houver underrun: trocar `aplay` por `pw-cat --playback -` no `StreamingSpeaker` e repetir.

## 7. VAD
- [ ] Frase curta (< 1 s) é capturada inteira.
- [ ] Pausa natural no meio de uma frase (ex.: "então… quero saber…") NÃO quebra o turno.
- [ ] Ruído de fundo (TV baixa, ventilador) NÃO dispara turno fantasma.

## Veredicto
- [ ] Aprovado para o cliente.
- [ ] Reprovado — motivos: ___
